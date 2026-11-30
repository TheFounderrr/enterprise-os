"""Enforce same-company task, request, document, shift, notification and audit references."""

from alembic import op

from app.tenant_preflight import PHASE_TWO_LINKS, migration_check_sql

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

UNIQUE_KEYS = {
    "projects": "uq_projects_company_id_id",
    "requests": "uq_requests_company_id_id",
}


def lock_tables():
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute(
        "LOCK TABLE users, projects, requests, tasks, documents, shifts, notifications, audit_events "
        "IN SHARE ROW EXCLUSIVE MODE"
    )


def upgrade():
    lock_tables()
    op.execute(migration_check_sql(PHASE_TWO_LINKS))
    for table, name in UNIQUE_KEYS.items():
        op.create_unique_constraint(name, table, ["company_id", "id"])
    for link in PHASE_TWO_LINKS:
        op.create_foreign_key(link.name, link.child, link.parent,
                              ["company_id", link.column], ["company_id", "id"])
        op.drop_constraint(f"{link.child}_{link.column}_fkey", link.child, type_="foreignkey")


def downgrade():
    lock_tables()
    for link in PHASE_TWO_LINKS:
        op.create_foreign_key(f"{link.child}_{link.column}_fkey", link.child, link.parent,
                              [link.column], ["id"])
        op.drop_constraint(link.name, link.child, type_="foreignkey")
    for table, name in UNIQUE_KEYS.items():
        op.drop_constraint(name, table, type_="unique")
