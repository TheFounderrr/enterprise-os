"""Reject unsupported user roles."""

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

CONSTRAINT = "ck_users_known_role"
KNOWN_ROLE = "role IN ('DIRECTOR', 'HR', 'MANAGER', 'EMPLOYEE')"


def upgrade():
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("LOCK TABLE users IN SHARE ROW EXCLUSIVE MODE")
    op.execute(f"""
DO $role_check$
DECLARE
    violations bigint;
BEGIN
    SELECT count(*) INTO violations FROM users WHERE ({KNOWN_ROLE}) IS NOT TRUE;
    IF violations > 0 THEN
        RAISE EXCEPTION USING MESSAGE =
            'Role preflight failed: {CONSTRAINT}=' || CAST(violations AS text);
    END IF;
END;
$role_check$
""")
    op.create_check_constraint(CONSTRAINT, "users", KNOWN_ROLE)


def downgrade():
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.drop_constraint(CONSTRAINT, "users", type_="check")
