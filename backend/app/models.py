from datetime import datetime, timezone
from unicodedata import normalize

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Index, Integer, JSON, LargeBinary, String, UniqueConstraint, event, false, func, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def now():
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Company(Base):
    __tablename__ = "companies"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(160), unique=True)
    demo: Mapped[bool] = mapped_column(default=False)


class LeaveSettings(Base):
    __tablename__ = "leave_settings"
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), primary_key=True)
    timezone: Mapped[str] = mapped_column(String(64))


class Tenant:
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class Department(Tenant, Base):
    __tablename__ = "departments"
    __table_args__ = (
        UniqueConstraint("company_id", "id", name="uq_departments_company_id_id"),
        ForeignKeyConstraint(["company_id", "parent_id"], ["departments.company_id", "departments.id"],
                             name="fk_departments_company_parent"),
        CheckConstraint("parent_id IS NULL OR parent_id <> id", name="ck_departments_parent_not_self"),
        Index("ix_departments_children", "company_id", "parent_id", "id"),
        Index("uq_departments_active_siblings", "company_id", func.coalesce(text("parent_id"), 0), "name_key",
              unique=True, postgresql_where=text("archived_at IS NULL"), sqlite_where=text("archived_at IS NULL")),
    )
    name: Mapped[str] = mapped_column(String(160))
    name_key: Mapped[str]
    description: Mapped[str] = mapped_column(server_default="")
    parent_id: Mapped[int | None]
    revision: Mapped[int] = mapped_column(server_default="1")
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    legacy_observed: Mapped[bool] = mapped_column(server_default=false())


def department_name_key(value):
    return normalize("NFKC", " ".join(value.split())).casefold()


@event.listens_for(Department, "before_insert")
@event.listens_for(Department, "before_update")
def set_department_name_key(mapper, connection, department):
    department.name_key = department_name_key(department.name)


class DepartmentParentChange(Tenant, Base):
    __tablename__ = "department_parent_changes"
    __table_args__ = (
        ForeignKeyConstraint(["company_id", "department_id"], ["departments.company_id", "departments.id"]),
        ForeignKeyConstraint(["company_id", "parent_id"], ["departments.company_id", "departments.id"]),
        ForeignKeyConstraint(["company_id", "actor_id"], ["users.company_id", "users.id"]),
        UniqueConstraint("company_id", "department_id", "revision"),
    )
    department_id: Mapped[int]
    parent_id: Mapped[int | None]
    actor_id: Mapped[int]
    revision: Mapped[int]


class User(Tenant, Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role IN ('DIRECTOR', 'HR', 'MANAGER', 'EMPLOYEE')", name="ck_users_known_role"),
        CheckConstraint("status IN ('INVITED', 'ACTIVE', 'DEACTIVATED')", name="ck_users_account_status"),
        UniqueConstraint("company_id", "id", name="uq_users_company_id_id"),
        ForeignKeyConstraint(["company_id", "department_id"], ["departments.company_id", "departments.id"],
                             name="fk_users_company_department"),
        ForeignKeyConstraint(["company_id", "manager_id"], ["users.company_id", "users.id"],
                             name="fk_users_company_manager"),
    )
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password: Mapped[str] = mapped_column(String(255))
    name: Mapped[str] = mapped_column(String(160))
    role: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(12), server_default="ACTIVE")
    department_id: Mapped[int | None]
    manager_id: Mapped[int | None]
    position: Mapped[str] = mapped_column(String(120), default="")
    phone: Mapped[str] = mapped_column(String(40), default="")
    leave_days: Mapped[int] = mapped_column(default=24)


class Session(Base):
    __tablename__ = "sessions"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    expires: Mapped[int]
    purpose: Mapped[str] = mapped_column(String(10))


class Invitation(Base):
    __tablename__ = "invitations"
    __table_args__ = (
        ForeignKeyConstraint(["company_id", "user_id"], ["users.company_id", "users.id"],
                             name="fk_invitations_company_user"),
    )
    user_id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int]
    email: Mapped[str] = mapped_column(String(254))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires: Mapped[int] = mapped_column(BigInteger)


class Attempt(Base):
    __tablename__ = "login_attempts"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    count: Mapped[int]
    expires: Mapped[int]


class Project(Tenant, Base):
    __tablename__ = "projects"
    __table_args__ = (
        UniqueConstraint("company_id", "id", name="uq_projects_company_id_id"),
        ForeignKeyConstraint(["company_id", "department_id"], ["departments.company_id", "departments.id"],
                             name="fk_projects_company_department"),
    )
    name: Mapped[str] = mapped_column(String(160))
    description: Mapped[str]
    deadline: Mapped[str] = mapped_column(String(10))
    department_id: Mapped[int]


class Task(Tenant, Base):
    __tablename__ = "tasks"
    __table_args__ = (
        ForeignKeyConstraint(["company_id", "user_id"], ["users.company_id", "users.id"],
                             name="fk_tasks_company_user"),
        ForeignKeyConstraint(["company_id", "project_id"], ["projects.company_id", "projects.id"],
                             name="fk_tasks_company_project"),
    )
    name: Mapped[str] = mapped_column(String(160))
    description: Mapped[str]
    deadline: Mapped[str] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(20), default="TODO")
    priority: Mapped[str] = mapped_column(String(10))
    user_id: Mapped[int] = mapped_column(index=True)
    project_id: Mapped[int]
    completed_on: Mapped[str | None] = mapped_column(String(10))


class Request(Tenant, Base):
    __tablename__ = "requests"
    __table_args__ = (
        UniqueConstraint("company_id", "id", name="uq_requests_company_id_id"),
        UniqueConstraint("company_id", "id", "user_id", name="uq_requests_company_id_user"),
        Index("ix_requests_review_queue", "company_id", "kind", "subtype", "status", "id"),
        ForeignKeyConstraint(["company_id", "user_id"], ["users.company_id", "users.id"],
                             name="fk_requests_company_user"),
    )
    user_id: Mapped[int] = mapped_column(index=True)
    kind: Mapped[str] = mapped_column(String(12))
    subtype: Mapped[str] = mapped_column(String(30), default="")
    start: Mapped[str] = mapped_column(String(10))
    end: Mapped[str] = mapped_column(String(10))
    comment: Mapped[str] = mapped_column(default="")
    status: Mapped[str] = mapped_column(String(15), default="PENDING")
    revision: Mapped[int] = mapped_column(server_default="1")
    leave_quarantine: Mapped[str | None] = mapped_column(String(24))


class LeaveEntitlement(Base):
    __tablename__ = "leave_entitlements"
    __table_args__ = (
        ForeignKeyConstraint(["company_id", "user_id"], ["users.company_id", "users.id"]),
        CheckConstraint("days IS NULL OR days BETWEEN 0 AND 366", name="ck_leave_entitlement_days"),
        CheckConstraint("year BETWEEN 1 AND 9999", name="ck_leave_entitlement_year"),
    )
    company_id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(primary_key=True)
    year: Mapped[int] = mapped_column(primary_key=True)
    days: Mapped[int | None]
    quarantined: Mapped[bool] = mapped_column(server_default=false())


class LeaveUsage(Base):
    __tablename__ = "leave_usage"
    __table_args__ = (
        ForeignKeyConstraint(["company_id", "request_id", "user_id"], ["requests.company_id", "requests.id", "requests.user_id"]),
        ForeignKeyConstraint(["company_id", "user_id", "year"], ["leave_entitlements.company_id", "leave_entitlements.user_id", "leave_entitlements.year"]),
        CheckConstraint("days BETWEEN 1 AND 366", name="ck_leave_usage_days"),
        Index("ix_leave_usage_period", "company_id", "user_id", "year"),
    )
    company_id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[int] = mapped_column(primary_key=True)
    year: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int]
    days: Mapped[int]


class LeaveReview(Tenant, Base):
    __tablename__ = "leave_reviews"
    __table_args__ = (
        ForeignKeyConstraint(["company_id", "request_id"], ["requests.company_id", "requests.id"]),
        ForeignKeyConstraint(["company_id", "reviewer_id"], ["users.company_id", "users.id"]),
        UniqueConstraint("company_id", "request_id", "revision"),
        CheckConstraint("outcome IN ('APPROVED', 'RETURNED', 'REJECTED')", name="ck_leave_review_outcome"),
    )
    request_id: Mapped[int]
    reviewer_id: Mapped[int]
    revision: Mapped[int]
    start: Mapped[str] = mapped_column(String(10))
    end: Mapped[str] = mapped_column(String(10))
    outcome: Mapped[str] = mapped_column(String(15))
    reason: Mapped[str]


class LeaveCommand(Base):
    __tablename__ = "leave_commands"
    __table_args__ = (
        ForeignKeyConstraint(["company_id", "actor_id"], ["users.company_id", "users.id"]),
        ForeignKeyConstraint(["company_id", "request_id"], ["requests.company_id", "requests.id"]),
    )
    company_id: Mapped[int] = mapped_column(primary_key=True)
    actor_id: Mapped[int] = mapped_column(primary_key=True)
    operation: Mapped[str] = mapped_column(String(12), primary_key=True)
    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    fingerprint: Mapped[str] = mapped_column(String(64))
    request_id: Mapped[int]
    response: Mapped[dict] = mapped_column(JSON)


class Document(Tenant, Base):
    __tablename__ = "documents"
    __table_args__ = (
        ForeignKeyConstraint(["company_id", "request_id"], ["requests.company_id", "requests.id"],
                             name="fk_documents_company_request"),
        UniqueConstraint("company_id", "id", name="uq_documents_company_id_id"),
        CheckConstraint("classification = 'MEDICAL'", name="ck_documents_classification"),
        CheckConstraint("state IN ('QUARANTINED', 'AVAILABLE', 'DELETED')", name="ck_documents_state"),
        CheckConstraint("state <> 'AVAILABLE' OR media IN ('application/pdf', 'image/jpeg', 'image/png')",
                        name="ck_documents_available_media"),
        Index("ix_documents_retention", "company_id", "updated_at", "id"),
    )
    request_id: Mapped[int] = mapped_column(unique=True)
    media: Mapped[str] = mapped_column(String(30))
    classification: Mapped[str] = mapped_column(String(12), default="MEDICAL", server_default="MEDICAL")
    state: Mapped[str] = mapped_column(String(12), default="QUARANTINED", server_default="QUARANTINED")


class DocumentContent(Base):
    __tablename__ = "document_content"
    __table_args__ = (
        ForeignKeyConstraint(["company_id", "document_id"], ["documents.company_id", "documents.id"],
                             name="fk_document_content_company_document"),
    )
    company_id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(primary_key=True)
    content: Mapped[bytes] = mapped_column(LargeBinary)


class SecurityEvent(Base):
    __tablename__ = "security_events"
    __table_args__ = (
        ForeignKeyConstraint(["company_id", "actor_id"], ["users.company_id", "users.id"],
                             name="fk_security_events_company_actor"),
        CheckConstraint("actor_id IS NULL OR company_id IS NOT NULL", name="ck_security_events_actor_company"),
        CheckConstraint("outcome IN ('SUCCESS', 'DENIED', 'ERROR')", name="ck_security_events_outcome"),
        Index("ix_security_events_company_id", "company_id", "id"),
        Index("ix_security_events_retention", "occurred_at", "id"),
    )
    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id"))
    actor_id: Mapped[int | None]
    event_type: Mapped[str] = mapped_column(String(40))
    resource_type: Mapped[str] = mapped_column(String(16))
    resource_id: Mapped[int | None]
    outcome: Mapped[str] = mapped_column(String(10))
    request_id: Mapped[str] = mapped_column(String(32))


class Shift(Tenant, Base):
    __tablename__ = "shifts"
    __table_args__ = (
        UniqueConstraint("user_id", "day"),
        ForeignKeyConstraint(["company_id", "user_id"], ["users.company_id", "users.id"],
                             name="fk_shifts_company_user"),
    )
    user_id: Mapped[int] = mapped_column(index=True)
    day: Mapped[str] = mapped_column(String(10))
    kind: Mapped[str] = mapped_column(String(10))


class Event(Tenant, Base):
    __tablename__ = "audit_events"
    __table_args__ = (
        ForeignKeyConstraint(["company_id", "actor_id"], ["users.company_id", "users.id"],
                             name="fk_audit_events_company_actor"),
    )
    actor_id: Mapped[int | None]
    entity: Mapped[str] = mapped_column(String(30), index=True)
    entity_id: Mapped[int]
    action: Mapped[str] = mapped_column(String(30))
    detail: Mapped[dict] = mapped_column(JSON, default=dict)


class Notification(Tenant, Base):
    __tablename__ = "notifications"
    __table_args__ = (
        ForeignKeyConstraint(["company_id", "user_id"], ["users.company_id", "users.id"],
                             name="fk_notifications_company_user"),
    )
    user_id: Mapped[int] = mapped_column(index=True)
    message: Mapped[str] = mapped_column(String(250))
    read: Mapped[bool] = mapped_column(default=False)

