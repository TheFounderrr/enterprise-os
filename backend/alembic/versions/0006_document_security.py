"""Separate document bytes and add security events."""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.add_column("documents", sa.Column("classification", sa.String(12), nullable=False, server_default="MEDICAL"))
    op.add_column("documents", sa.Column("state", sa.String(12), nullable=False, server_default="QUARANTINED"))
    op.create_unique_constraint("uq_documents_company_id_id", "documents", ["company_id", "id"])
    op.create_check_constraint("ck_documents_classification", "documents", "classification = 'MEDICAL'")
    op.create_check_constraint("ck_documents_state", "documents", "state IN ('QUARANTINED', 'AVAILABLE', 'DELETED')")
    op.create_check_constraint("ck_documents_available_media", "documents",
                               "state <> 'AVAILABLE' OR media IN ('application/pdf', 'image/jpeg', 'image/png')")
    op.create_index("ix_documents_retention", "documents", ["company_id", "updated_at", "id"])
    op.create_table(
        "document_content",
        sa.Column("company_id", sa.Integer(), primary_key=True),
        sa.Column("document_id", sa.Integer(), primary_key=True),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.ForeignKeyConstraint(["company_id", "document_id"], ["documents.company_id", "documents.id"],
                                name="fk_document_content_company_document"),
    )
    op.execute("INSERT INTO document_content SELECT company_id, id, content FROM documents")
    op.drop_column("documents", "content")
    op.create_table(
        "security_events",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("company_id", sa.Integer(), sa.ForeignKey("companies.id")),
        sa.Column("actor_id", sa.Integer()),
        sa.Column("event_type", sa.String(40), nullable=False),
        sa.Column("resource_type", sa.String(16), nullable=False),
        sa.Column("resource_id", sa.Integer()),
        sa.Column("outcome", sa.String(10), nullable=False),
        sa.Column("request_id", sa.String(32), nullable=False),
        sa.ForeignKeyConstraint(["company_id", "actor_id"], ["users.company_id", "users.id"],
                                name="fk_security_events_company_actor"),
        sa.CheckConstraint("actor_id IS NULL OR company_id IS NOT NULL", name="ck_security_events_actor_company"),
        sa.CheckConstraint("outcome IN ('SUCCESS', 'DENIED', 'ERROR')", name="ck_security_events_outcome"),
    )
    op.create_index("ix_security_events_company_id", "security_events", ["company_id", "id"])
    op.create_index("ix_security_events_retention", "security_events", ["occurred_at", "id"])
    op.execute("""
        CREATE FUNCTION reject_security_event_update() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'Security events cannot be updated';
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER security_events_no_update BEFORE UPDATE ON security_events
        FOR EACH ROW EXECUTE FUNCTION reject_security_event_update()
    """)


def downgrade():
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM security_events)
                OR EXISTS (SELECT 1 FROM documents WHERE state <> 'QUARANTINED')
                OR EXISTS (
                    SELECT 1 FROM documents d LEFT JOIN document_content c
                    ON (c.company_id, c.document_id) = (d.company_id, d.id)
                    WHERE c.document_id IS NULL
                )
            THEN
                RAISE EXCEPTION 'Document security downgrade blocked by lifecycle or audit data';
            END IF;
        END;
        $$
    """)
    op.add_column("documents", sa.Column("content", sa.LargeBinary()))
    op.execute("""
        UPDATE documents d SET content = c.content FROM document_content c
        WHERE (c.company_id, c.document_id) = (d.company_id, d.id)
    """)
    op.alter_column("documents", "content", nullable=False)
    op.drop_table("document_content")
    op.drop_table("security_events")
    op.execute("DROP FUNCTION reject_security_event_update()")
    op.drop_index("ix_documents_retention", table_name="documents")
    for name in ("ck_documents_available_media", "ck_documents_state", "ck_documents_classification",
                 "uq_documents_company_id_id"):
        op.drop_constraint(name, "documents")
    op.drop_column("documents", "state")
    op.drop_column("documents", "classification")
