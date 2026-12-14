"""Department hierarchy and observed legacy roots."""
from unicodedata import normalize

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"


def upgrade():
    db = op.get_bind()
    db.exec_driver_sql("SET LOCAL lock_timeout = '5s'")
    db.exec_driver_sql("LOCK TABLE departments IN SHARE ROW EXCLUSIVE MODE")
    rows = db.execute(sa.text("SELECT id, company_id, name FROM departments")).all()
    keys = [(row.company_id, normalize("NFKC", " ".join(row.name.split())).casefold()) for row in rows]
    if len(set(keys)) != len(keys) or any(not key for _, key in keys):
        raise RuntimeError("Organization preflight failed: duplicate or empty normalized root names")
    op.add_column("departments", sa.Column("name_key", sa.String()))
    op.add_column("departments", sa.Column("description", sa.String(), nullable=False, server_default=""))
    op.add_column("departments", sa.Column("parent_id", sa.Integer()))
    op.add_column("departments", sa.Column("revision", sa.Integer(), nullable=False, server_default="1"))
    op.add_column("departments", sa.Column("archived_at", sa.DateTime(timezone=True)))
    op.add_column("departments", sa.Column("legacy_observed", sa.Boolean(), nullable=False, server_default=sa.false()))
    if rows:
        departments = sa.table("departments", sa.column("id"), sa.column("name_key"), sa.column("legacy_observed"))
        db.execute(departments.update().where(departments.c.id == sa.bindparam("department_id"))
                   .values(name_key=sa.bindparam("normalized_name"), legacy_observed=True),
                   [{"department_id": row.id, "normalized_name": key} for row, (_, key) in zip(rows, keys)])
    op.alter_column("departments", "name_key", nullable=False)
    op.drop_constraint("departments_company_id_name_key", "departments", type_="unique")
    op.create_foreign_key("fk_departments_company_parent", "departments", "departments",
                          ["company_id", "parent_id"], ["company_id", "id"])
    op.create_check_constraint("ck_departments_parent_not_self", "departments", "parent_id IS NULL OR parent_id <> id")
    op.create_index("ix_departments_children", "departments", ["company_id", "parent_id", "id"])
    op.create_index("uq_departments_active_siblings", "departments", ["company_id", sa.text("coalesce(parent_id, 0)"), "name_key"],
                    unique=True, postgresql_where=sa.text("archived_at IS NULL"))
    op.create_table(
        "department_parent_changes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("company_id", sa.Integer(), sa.ForeignKey("companies.id"), nullable=False, index=True),
        sa.Column("department_id", sa.Integer(), nullable=False),
        sa.Column("parent_id", sa.Integer()),
        sa.Column("actor_id", sa.Integer(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["company_id", "department_id"], ["departments.company_id", "departments.id"]),
        sa.ForeignKeyConstraint(["company_id", "parent_id"], ["departments.company_id", "departments.id"]),
        sa.ForeignKeyConstraint(["company_id", "actor_id"], ["users.company_id", "users.id"]),
        sa.UniqueConstraint("company_id", "department_id", "revision"),
    )


def downgrade():
    db = op.get_bind()
    if db.execute(sa.text("""
        SELECT 1 FROM departments WHERE revision <> 1 OR archived_at IS NOT NULL
            OR parent_id IS NOT NULL OR description <> ''
        UNION ALL SELECT 1 FROM department_parent_changes LIMIT 1
    """)).scalar():
        raise RuntimeError("Organization downgrade blocked: organization history or metadata exists")
    op.drop_table("department_parent_changes")
    op.drop_index("uq_departments_active_siblings", table_name="departments")
    op.drop_index("ix_departments_children", table_name="departments")
    op.drop_constraint("ck_departments_parent_not_self", "departments", type_="check")
    op.drop_constraint("fk_departments_company_parent", "departments", type_="foreignkey")
    op.create_unique_constraint("departments_company_id_name_key", "departments", ["company_id", "name"])
    for column in ("legacy_observed", "archived_at", "revision", "parent_id", "description", "name_key"):
        op.drop_column("departments", column)
