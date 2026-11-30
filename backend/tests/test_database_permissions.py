import secrets
from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.models import Company, Request, User, now
from app.security_retention import expire_audit, expire_documents
from test_tenant_integrity import migrate, postgres_schema


def test_separate_runtime_migration_and_retention_roles(postgres_schema, migrate):
    engine, _ = postgres_schema
    migrate("upgrade", "head")
    suffix = secrets.token_hex(6)
    migrator, runtime, retention = (f"ci_{kind}_{suffix}" for kind in ("migration", "runtime", "retention"))
    with engine.connect() as db, db.begin() as transaction:
        old = now() - timedelta(days=400)
        with Session(bind=db) as fixtures:
            company = Company(name="Synthetic tenant")
            fixtures.add(company)
            fixtures.flush()
            employee = User(company_id=company.id, email="fixture@example.invalid", name="Fixture",
                            role="EMPLOYEE", password="")
            fixtures.add(employee)
            fixtures.flush()
            request = Request(company_id=company.id, user_id=employee.id, kind="SICK", status="APPROVED",
                              start="2020-01-01", end="2020-01-01", updated_at=old)
            fixtures.add(request)
            fixtures.flush()
            ids = {"company": company.id, "request": request.id, "updated_at": old}
        schema = db.scalar(text("SELECT current_schema()"))
        assert schema.startswith("tenant_test_") and schema.isidentifier()
        for role in (migrator, runtime, retention):
            db.execute(text(f"CREATE ROLE {role} NOLOGIN"))
            db.execute(text(f"GRANT USAGE ON SCHEMA {schema} TO {role}"))
        db.execute(text(f"GRANT CREATE ON SCHEMA {schema} TO {migrator}"))
        for table in ("security_events", "documents", "document_content"):
            db.execute(text(f"ALTER TABLE {table} OWNER TO {migrator}"))
        db.execute(text(f"GRANT SELECT, INSERT ON security_events TO {runtime}"))
        db.execute(text(f"GRANT USAGE ON SEQUENCE security_events_id_seq TO {runtime}, {retention}"))
        db.execute(text(f"GRANT SELECT, INSERT ON documents, document_content TO {runtime}"))
        db.execute(text(f"GRANT UPDATE (media, state, updated_at) ON documents TO {runtime}"))
        db.execute(text(f"GRANT UPDATE (content) ON document_content TO {runtime}"))
        db.execute(text(f"GRANT USAGE ON SEQUENCE documents_id_seq TO {runtime}"))
        db.execute(text(f"GRANT SELECT, INSERT, DELETE ON security_events TO {retention}"))
        db.execute(text(f"GRANT SELECT ON documents TO {retention}"))
        db.execute(text(f"GRANT SELECT (company_id, id, status, updated_at) ON requests TO {retention}"))
        db.execute(text(f"GRANT SELECT (company_id, document_id), DELETE ON document_content TO {retention}"))
        db.execute(text(f"GRANT UPDATE (state, updated_at) ON documents TO {retention}"))
        db.execute(text(f"SET LOCAL ROLE {runtime}"))
        assert not db.scalar(text("SELECT rolsuper FROM pg_roles WHERE rolname = current_user"))
        assert db.scalar(text("SELECT tableowner FROM pg_tables WHERE schemaname = current_schema() "
                              "AND tablename = 'security_events'")) == migrator
        identifier = uuid4().hex
        db.execute(text("INSERT INTO security_events (occurred_at, event_type, resource_type, outcome, request_id) "
                        "VALUES (now(), 'LOGIN', 'ACCOUNT', 'DENIED', :identifier)"), {"identifier": identifier})
        document_id = db.scalar(text(
            "INSERT INTO documents (company_id, request_id, state, media, created_at, updated_at) "
            "VALUES (:company, :request, 'AVAILABLE', 'application/pdf', now(), :updated_at) RETURNING id"
        ), ids)
        db.execute(text("INSERT INTO document_content VALUES (:company, :document, :content)"),
                   {"company": ids["company"], "document": document_id, "content": b"synthetic"})
        assert db.scalar(text("SELECT content FROM document_content")) == b"synthetic"
        for sql in ("UPDATE security_events SET outcome = 'SUCCESS'", "DELETE FROM security_events",
                    "TRUNCATE security_events", "DELETE FROM document_content"):
            with pytest.raises(DBAPIError) as rejected, db.begin_nested():
                db.execute(text(sql))
            assert rejected.value.orig.sqlstate == "42501"
        assert db.scalar(text("SELECT has_table_privilege(current_user, 'document_content', 'SELECT')"))
        db.execute(text("RESET ROLE"))
        db.execute(text(f"SET LOCAL ROLE {retention}"))
        with Session(bind=db) as maintenance:
            assert expire_audit(maintenance, None, now() + timedelta(seconds=1), 10, True) == 1
            assert expire_documents(maintenance, ids["company"], now() - timedelta(days=365), 10, True) == 1
            maintenance.flush()
        assert not db.scalar(text("SELECT has_column_privilege(current_user, 'document_content', 'content', 'SELECT')"))
        assert not db.scalar(text("SELECT has_column_privilege(current_user, 'documents', 'media', 'UPDATE')"))
        assert not db.scalar(text("SELECT has_table_privilege(current_user, 'users', 'UPDATE')"))
        transaction.rollback()
