"""Enforce same-company department and manager references."""

from alembic import op

from app.tenant_preflight import PHASE_ONE_LINKS

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

UNIQUE_KEYS = {
    "departments": "uq_departments_company_id_id",
    "users": "uq_users_company_id_id",
}


def upgrade():
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("LOCK TABLE departments, users, projects IN SHARE ROW EXCLUSIVE MODE")
    # Server-side diagnostics also work when generating Alembic offline SQL.
    checks = "\n".join(
        f"SELECT ({link.count_sql()}) INTO violations; "
        f"IF violations > 0 THEN findings := array_append(findings, "
        f"'{link.name}=' || CAST(violations AS text)); END IF;"
        for link in PHASE_ONE_LINKS
    )
    op.execute(f"""
DO $tenant_check$
DECLARE
    violations bigint;
    findings text[] := ARRAY[]::text[];
BEGIN
    {checks}
    IF cardinality(findings) > 0 THEN
        RAISE EXCEPTION USING MESSAGE =
            'Tenant integrity preflight failed: ' || array_to_string(findings, ', ');
    END IF;
END;
$tenant_check$
""")
    for table, name in UNIQUE_KEYS.items():
        op.create_unique_constraint(name, table, ["company_id", "id"])
    for link in PHASE_ONE_LINKS:
        op.create_foreign_key(link.name, link.child, link.parent,
                              ["company_id", link.column], ["company_id", "id"])
        op.drop_constraint(f"{link.child}_{link.column}_fkey", link.child, type_="foreignkey")


def downgrade():
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("LOCK TABLE departments, users, projects IN SHARE ROW EXCLUSIVE MODE")
    for link in PHASE_ONE_LINKS:
        op.create_foreign_key(f"{link.child}_{link.column}_fkey", link.child, link.parent,
                              [link.column], ["id"])
        op.drop_constraint(link.name, link.child, type_="foreignkey")
    for table, name in UNIQUE_KEYS.items():
        op.drop_constraint(name, table, type_="unique")
