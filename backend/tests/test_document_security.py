from contextlib import nullcontext
from datetime import timedelta
from unittest.mock import Mock

import pytest
from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session

from app import documents
from app.models import Company, Document, DocumentContent, SecurityEvent, now
from app.security_audit import Action, record_event
from app.security_retention import expire_audit
from test_tenant_integrity import legacy_links, migrate, postgres_schema, two_companies


@pytest.mark.parametrize(("reply", "status"), [
    (b"stream: OK\0", None),
    (b"stream: test FOUND\0", 422),
    (b"INSTREAM size limit exceeded. ERROR\0", 503),
    (b"stream: OK", 503),
])
def test_scanner_protocol_requires_an_explicit_clean_verdict(monkeypatch, reply, status):
    monkeypatch.setenv("CLAMD_LOCAL_PORT", "3310")
    connection = Mock()
    connection.recv.side_effect = [reply, b""]
    monkeypatch.setattr(documents.socket, "create_connection", lambda *args, **kwargs: nullcontext(connection))
    if status is None:
        documents.scan(b"fixture")
        assert connection.sendall.call_args_list[0].args == (b"zINSTREAM\0",)
        assert connection.sendall.call_args_list[-1].args == (b"\0" * 4,)
    else:
        with pytest.raises(HTTPException) as rejected:
            documents.scan(b"fixture")
        assert rejected.value.status_code == status


def test_scanner_timeout_fails_closed(monkeypatch):
    monkeypatch.setenv("CLAMD_LOCAL_PORT", "3310")
    connection = Mock()
    connection.recv.side_effect = TimeoutError
    monkeypatch.setattr(documents.socket, "create_connection", lambda *args, **kwargs: nullcontext(connection))
    with pytest.raises(HTTPException) as rejected:
        documents.scan(b"fixture")
    assert rejected.value.status_code == 503


def test_0006_quarantines_legacy_bytes_and_protects_audit(postgres_schema, migrate, legacy_links):
    engine, _ = postgres_schema
    old = legacy_links[6][0]
    migrate("upgrade", "head")
    with Session(engine) as db, db.begin():
        document = db.get(Document, old.id)
        assert (document.state, document.classification) == ("QUARANTINED", "MEDICAL")
        assert db.get(DocumentContent, (old.company_id, old.id)).content == b"fixture-only"
        other = db.scalar(select(Company.id).where(Company.id != old.company_id))
        record_event(db, Action.AUDIT_VIEW, tenant_id=old.company_id)
    with pytest.raises(IntegrityError), Session(engine) as db, db.begin():
        db.add(DocumentContent(company_id=other, document_id=old.id, content=b"synthetic"))
    with pytest.raises(DBAPIError), Session(engine) as db, db.begin():
        db.execute(update(SecurityEvent).values(outcome="DENIED"))
    blocked = migrate("downgrade", "0005", succeeds=False)
    assert "Document security downgrade blocked" in blocked.stderr
    with Session(engine) as db, db.begin():
        cutoff = now() + timedelta(seconds=5)
        assert expire_audit(db, other, cutoff, 10, True) == 0
        assert expire_audit(db, old.company_id, cutoff, 10, False) == 1
    migrate("check")
