"""Explicit operator maintenance for medical document and audit retention."""

import argparse
from datetime import timedelta

from sqlalchemy import delete, select
from sqlalchemy.exc import SQLAlchemyError

from .config import Database
from .models import Document, DocumentContent, Request, SecurityEvent, now
from .security_audit import Action, record_event


def expire_documents(db, company_id, cutoff, limit, apply):
    query = select(Document).join(Request, (Request.id == Document.request_id)
                                  & (Request.company_id == Document.company_id)).where(
        Document.company_id == company_id, Document.state != "DELETED", Document.updated_at < cutoff,
        Request.status.in_(("APPROVED", "REJECTED")), Request.updated_at < cutoff,
    ).order_by(Document.updated_at, Document.id).limit(limit)
    if not apply:
        return len(list(db.scalars(query.with_only_columns(Document.id))))
    rows = list(db.scalars(query.with_for_update(of=Document, skip_locked=True)))
    for row in rows:
        db.execute(delete(DocumentContent).where(DocumentContent.company_id == company_id,
                                                 DocumentContent.document_id == row.id))
        row.state = "DELETED"
        record_event(db, Action.DOCUMENT_DELETED, tenant_id=company_id, target_id=row.id)
    return len(rows)


def expire_audit(db, company_id, cutoff, limit, apply):
    query = select(SecurityEvent.id).where(SecurityEvent.company_id == company_id,
                                           SecurityEvent.occurred_at < cutoff).order_by(
        SecurityEvent.occurred_at, SecurityEvent.id,
    ).limit(limit)
    if not apply:
        return len(list(db.scalars(query)))
    removed = db.execute(delete(SecurityEvent).where(SecurityEvent.company_id == company_id,
                                                     SecurityEvent.id.in_(query)))
    if removed.rowcount:
        record_event(db, Action.AUDIT_RETENTION, tenant_id=company_id)
    return removed.rowcount


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("resource", choices=("documents", "audit"))
    scope = parser.add_mutually_exclusive_group(required=True)
    scope.add_argument("--company", type=int)
    scope.add_argument("--unattributed", action="store_true")
    parser.add_argument("--days", type=int, default=365)
    parser.add_argument("--limit", type=int, default=100)
    parser.add_argument("--apply", action="store_true", help="Commit the listed batch instead of previewing its count.")
    args = parser.parse_args()
    if (not 1 <= args.days <= 36500 or not 1 <= args.limit <= 1000
            or (args.company is not None and args.company < 1)
            or (args.resource == "documents" and args.unattributed)):
        parser.error("Invalid retention scope, age or batch size.")
    operation = expire_documents if args.resource == "documents" else expire_audit
    try:
        with Database.begin() as db:
            count = operation(db, args.company, now() - timedelta(days=args.days), args.limit, args.apply)
    except SQLAlchemyError:
        parser.exit(1, "Retention transaction failed. No batch was committed.\n")
    print(f"{'Applied' if args.apply else 'Dry run'}: {count} record(s).")


if __name__ == "__main__":
    main()
