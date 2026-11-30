"""Add account status and tenant-bound activation invitations."""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.add_column("users", sa.Column("status", sa.String(12), nullable=False, server_default="ACTIVE"))
    op.create_check_constraint("ck_users_account_status", "users",
                               "status IN ('INVITED', 'ACTIVE', 'DEACTIVATED')")
    op.create_table(
        "invitations",
        sa.Column("user_id", sa.Integer(), primary_key=True),
        sa.Column("company_id", sa.Integer(), nullable=False),
        sa.Column("email", sa.String(254), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("expires", sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(["company_id", "user_id"], ["users.company_id", "users.id"],
                                name="fk_invitations_company_user"),
    )


def downgrade():
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("LOCK TABLE users, invitations IN SHARE ROW EXCLUSIVE MODE")
    op.execute("""
DO $identity_downgrade$
BEGIN
    IF EXISTS (SELECT 1 FROM users WHERE status <> 'ACTIVE')
       OR EXISTS (SELECT 1 FROM invitations) THEN
        RAISE EXCEPTION 'Identity downgrade blocked: non-active accounts or pending invitations exist';
    END IF;
END;
$identity_downgrade$
""")
    op.drop_table("invitations")
    op.drop_constraint("ck_users_account_status", "users", type_="check")
    op.drop_column("users", "status")
