"""Add annual leave accounting and preserve unresolved legacy usage."""
from collections import defaultdict
from datetime import date

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"


def reconstruct(db, entitlements, usage):
    groups = defaultdict(list)
    unresolved = {}
    charges = []
    requests = sa.table("requests", sa.column("id"), sa.column("company_id"),
                        sa.column("user_id"), sa.column("leave_quarantine"))

    def quarantine(row, reason):
        db.execute(requests.update().where(requests.c.id == row.id,
                                         requests.c.company_id == row.company_id)
                   .values(leave_quarantine=reason))

    rows = db.execute(sa.text(
        "SELECT id, company_id, user_id, start, \"end\" FROM requests "
        "WHERE kind = 'LEAVE' AND subtype = 'ANNUAL' AND status = 'APPROVED'"
    ))
    for row in rows:
        try:
            start, end = date.fromisoformat(row.start), date.fromisoformat(row.end)
            if start.isoformat() != row.start or end.isoformat() != row.end or not 0 <= (end - start).days <= 365:
                raise ValueError()
        except (TypeError, ValueError):
            quarantine(row, "INVALID_DATES")
            continue
        groups[row.company_id, row.user_id].append((start, end, row))
    for (company, user), spans in groups.items():
        conflicts = set()
        previous = None
        latest = None
        for start, end, row in sorted(spans, key=lambda item: (item[0], item[1], item[2].id)):
            if latest is None or start > latest:
                latest = end
            else:
                conflicts.add(previous)
                conflicts.add(row.id)
                latest = max(end, latest)
            previous = row.id
        for start, end, row in spans:
            blocked = row.id in conflicts
            if blocked:
                quarantine(row, "OVERLAP")
            for year in range(start.year, end.year + 1):
                key = company, user, year
                unresolved[key] = unresolved.get(key, False) or blocked
                if not blocked:
                    days = (min(end, date(year, 12, 31)) - max(start, date(year, 1, 1))).days + 1
                    charges.append(dict(company_id=company, user_id=user, request_id=row.id, year=year, days=days))
    if unresolved:
        db.execute(entitlements.insert(), [
            dict(company_id=company, user_id=user, year=year, days=None, quarantined=blocked)
            for (company, user, year), blocked in unresolved.items()
        ])
    if charges:
        db.execute(usage.insert(), charges)


def upgrade():
    op.create_table(
        "leave_settings",
        sa.Column("company_id", sa.Integer(), sa.ForeignKey("companies.id"), primary_key=True),
        sa.Column("timezone", sa.String(64), nullable=False),
    )
    op.add_column("requests", sa.Column("revision", sa.Integer(), nullable=False, server_default="1"))
    op.add_column("requests", sa.Column("leave_quarantine", sa.String(24)))
    op.create_unique_constraint("uq_requests_company_id_user", "requests", ["company_id", "id", "user_id"])
    op.create_index("ix_requests_review_queue", "requests", ["company_id", "kind", "subtype", "status", "id"])
    entitlements = op.create_table(
        "leave_entitlements",
        sa.Column("company_id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), primary_key=True),
        sa.Column("year", sa.Integer(), primary_key=True),
        sa.Column("days", sa.Integer()),
        sa.Column("quarantined", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.ForeignKeyConstraint(["company_id", "user_id"], ["users.company_id", "users.id"]),
        sa.CheckConstraint("days IS NULL OR days BETWEEN 0 AND 366", name="ck_leave_entitlement_days"),
        sa.CheckConstraint("year BETWEEN 1 AND 9999", name="ck_leave_entitlement_year"),
    )
    usage = op.create_table(
        "leave_usage",
        sa.Column("company_id", sa.Integer(), primary_key=True),
        sa.Column("request_id", sa.Integer(), primary_key=True),
        sa.Column("year", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("days", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["company_id", "request_id", "user_id"], ["requests.company_id", "requests.id", "requests.user_id"]),
        sa.ForeignKeyConstraint(["company_id", "user_id", "year"], ["leave_entitlements.company_id", "leave_entitlements.user_id", "leave_entitlements.year"]),
        sa.CheckConstraint("days BETWEEN 1 AND 366", name="ck_leave_usage_days"),
    )
    op.create_index("ix_leave_usage_period", "leave_usage", ["company_id", "user_id", "year"])
    op.create_table(
        "leave_reviews",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("company_id", sa.Integer(), sa.ForeignKey("companies.id"), nullable=False, index=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("request_id", sa.Integer(), nullable=False),
        sa.Column("reviewer_id", sa.Integer(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("start", sa.String(10), nullable=False),
        sa.Column("end", sa.String(10), nullable=False),
        sa.Column("outcome", sa.String(15), nullable=False),
        sa.Column("reason", sa.String(), nullable=False),
        sa.ForeignKeyConstraint(["company_id", "request_id"], ["requests.company_id", "requests.id"]),
        sa.ForeignKeyConstraint(["company_id", "reviewer_id"], ["users.company_id", "users.id"]),
        sa.UniqueConstraint("company_id", "request_id", "revision"),
        sa.CheckConstraint("outcome IN ('APPROVED', 'RETURNED', 'REJECTED')", name="ck_leave_review_outcome"),
    )
    op.execute("""
        CREATE FUNCTION prevent_leave_review_mutation() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN RAISE EXCEPTION 'Leave reviews are immutable'; END;
        $$;
    """)
    op.execute("""
        CREATE TRIGGER leave_reviews_immutable BEFORE UPDATE OR DELETE ON leave_reviews
        FOR EACH ROW EXECUTE FUNCTION prevent_leave_review_mutation()
    """)
    op.create_table(
        "leave_commands",
        sa.Column("company_id", sa.Integer(), primary_key=True),
        sa.Column("actor_id", sa.Integer(), primary_key=True),
        sa.Column("operation", sa.String(12), primary_key=True),
        sa.Column("key", sa.String(100), primary_key=True),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("request_id", sa.Integer(), nullable=False),
        sa.Column("response", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(["company_id", "actor_id"], ["users.company_id", "users.id"]),
        sa.ForeignKeyConstraint(["company_id", "request_id"], ["requests.company_id", "requests.id"]),
    )
    reconstruct(op.get_bind(), entitlements, usage)


def downgrade():
    db = op.get_bind()
    for table in ("leave_settings", "leave_entitlements", "leave_usage", "leave_reviews", "leave_commands"):
        if db.execute(sa.select(sa.literal(1)).select_from(sa.table(table)).limit(1)).scalar():
            raise RuntimeError("Leave downgrade blocked because annual leave records exist.")
    if db.execute(sa.text(
        "SELECT 1 FROM requests WHERE revision <> 1 OR leave_quarantine IS NOT NULL LIMIT 1"
    )).scalar():
        raise RuntimeError("Leave downgrade blocked because request revisions or quarantines exist.")
    for table in ("leave_commands", "leave_reviews", "leave_usage", "leave_entitlements", "leave_settings"):
        op.drop_table(table)
    op.execute("DROP FUNCTION prevent_leave_review_mutation()")
    op.drop_index("ix_requests_review_queue", table_name="requests")
    op.drop_constraint("uq_requests_company_id_user", "requests", type_="unique")
    op.drop_column("requests", "leave_quarantine")
    op.drop_column("requests", "revision")
