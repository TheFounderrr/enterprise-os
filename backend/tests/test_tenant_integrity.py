import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import DateTime, LargeBinary, MetaData, String, Table, create_engine, delete, insert, inspect, select, update
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column
from sqlalchemy.schema import CreateSchema, DropSchema

from app import tenant_preflight
from app.models import Company, Department, Document, Event, Notification, Project, Request, Shift, Task, User, now

BACKEND = Path(__file__).resolve().parents[1]


def historical_user(db, **fields):
    table = Table("users", MetaData(), autoload_with=db.connection())
    row = db.execute(insert(table).values(position="", phone="", leave_days=24,
                                         created_at=now(), updated_at=now(), **fields)
                     .returning(*table.columns)).mappings().one()
    return User(status="ACTIVE", **row)


class HistoricalBase(DeclarativeBase):
    pass


class HistoricalDepartment(HistoricalBase):
    __tablename__ = "departments"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int]
    name: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class HistoricalDocument(HistoricalBase):
    __tablename__ = "documents"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int]
    request_id: Mapped[int]
    media: Mapped[str] = mapped_column(String(30))
    content: Mapped[bytes] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class HistoricalRequest(HistoricalBase):
    __tablename__ = "requests"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int]
    user_id: Mapped[int]
    kind: Mapped[str]
    subtype: Mapped[str] = mapped_column(default="")
    start: Mapped[str]
    end: Mapped[str]
    status: Mapped[str] = mapped_column(default="PENDING")
    comment: Mapped[str] = mapped_column(default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


@pytest.fixture
def postgres_schema():
    value = os.environ.get("ENTERPRISE_TEST_DATABASE_URL")
    if not value:
        if os.environ.get("ENTERPRISE_REQUIRE_POSTGRES") == "1":
            pytest.fail("PostgreSQL integration is mandatory and ENTERPRISE_TEST_DATABASE_URL is missing.")
        pytest.skip("Set ENTERPRISE_TEST_DATABASE_URL to run PostgreSQL tenant integrity tests.")
    url = make_url(value)
    if url.get_backend_name() != "postgresql" or url.database != "enterprise_test":
        pytest.fail("Tenant integrity tests require a disposable PostgreSQL database named enterprise_test.")
    admin = create_engine(url)
    schema = f"tenant_test_{uuid4().hex}"
    try:
        with admin.begin() as connection:
            assert connection.dialect.server_version_info[0] == 16
            connection.execute(CreateSchema(schema))
        options = " ".join(filter(None, (url.query.get("options"), f"-csearch_path={schema}")))
        scoped_url = url.update_query_dict({"options": options})
        engine = create_engine(scoped_url)
        try:
            yield engine, scoped_url
        finally:
            engine.dispose()
            with admin.begin() as connection:
                connection.execute(DropSchema(schema, cascade=True))
    finally:
        admin.dispose()


def run_backend(url, *args):
    env = {**os.environ, "DATABASE_URL": url.render_as_string(hide_password=False)}
    return subprocess.run([sys.executable, "-m", *args], cwd=BACKEND, env=env,
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)


@pytest.fixture
def migrate(postgres_schema):
    _, url = postgres_schema

    def run(*args, succeeds=True):
        result = run_backend(url, "alembic", *args)
        assert (result.returncode == 0) is succeeds, result.stderr
        return result

    return run


@pytest.fixture
def two_companies(postgres_schema, migrate):
    engine, _ = postgres_schema
    migrate("upgrade", "0001")
    result = []
    with Session(engine, expire_on_commit=False) as db, db.begin():
        for label in ("alpha", "beta"):
            company = Company(name=label)
            db.add(company)
            db.flush()
            department = HistoricalDepartment(company_id=company.id, name="Synthetic department")
            db.add(department)
            db.flush()
            manager = historical_user(db, company_id=company.id, department_id=department.id, name="Synthetic manager",
                           email=f"manager.{label}@example.invalid", password="fixture-only", role="MANAGER")
            employee = historical_user(db, company_id=company.id, department_id=department.id, manager_id=manager.id,
                            name="Synthetic employee", email=f"employee.{label}@example.invalid",
                            password="fixture-only", role="EMPLOYEE")
            project = Project(company_id=company.id, department_id=department.id, name="Synthetic project",
                              description="", deadline="2030-01-01")
            db.add(project)
            db.flush()
            result.append((company, department, manager, employee, project))
    return result


def test_migrate_empty(postgres_schema, migrate):
    engine, url = postgres_schema
    migrate("upgrade", "head")
    migrate("check")
    with engine.connect() as connection:
        assert not any(tenant_preflight.violation_counts(connection).values())
        assert {fk["name"] for fk in inspect(connection).get_foreign_keys("users")} == {
            "users_company_id_fkey", "fk_users_company_department", "fk_users_company_manager",
        }
    preflight = run_backend(url, "app.tenant_preflight")
    assert preflight.returncode == 0
    assert len(json.loads(preflight.stdout)) == 11


def test_upgrade_preserves_data_and_enforces_tenant_links(postgres_schema, migrate, two_companies):
    engine, _ = postgres_schema
    alpha, beta = two_companies
    company, department, manager, employee, project = alpha
    migrate("upgrade", "head")
    with Session(engine) as db:
        assert db.get(User, employee.id).manager_id == manager.id
        assert db.get(User, manager.id).manager_id is None
        assert db.get(Project, project.id).department_id == department.id
    with Session(engine) as db, db.begin():
        db.add(User(company_id=company.id, name="Unassigned", email="unassigned@example.invalid",
                    password="fixture-only", role="EMPLOYEE"))
    links = (
        (User, employee.id, "department_id", beta[1].id, "fk_users_company_department"),
        (User, employee.id, "manager_id", beta[2].id, "fk_users_company_manager"),
        (Project, project.id, "department_id", beta[1].id, "fk_projects_company_department"),
    )
    for model, key, field, other_id, constraint in links:
        with pytest.raises(IntegrityError) as rejected, engine.begin() as connection:
            connection.execute(update(model).where(model.id == key).values({field: other_id}))
        assert rejected.value.orig.diag.constraint_name == constraint
    with pytest.raises(IntegrityError) as rejected, Session(engine) as db, db.begin():
        db.add(Project(company_id=company.id, department_id=beta[1].id,
                       name="Rejected", description="", deadline="2030-01-01"))
    assert rejected.value.orig.diag.constraint_name == "fk_projects_company_department"
    migrate("downgrade", "0001")
    migrate("upgrade", "head")


def test_preflight_counts_and_failed_upgrade_preserve_legacy_data(postgres_schema, migrate, two_companies):
    engine, url = postgres_schema
    alpha, beta = two_companies
    company, _, _, employee, project = alpha
    other_company, other_department, other_manager, other_employee, other_project = beta
    with Session(engine) as db, db.begin():
        db.execute(update(User).where(User.id == employee.id).values(
            department_id=other_department.id, manager_id=other_manager.id, role="UNKNOWN"))
        db.execute(update(Project).where(Project.id == project.id).values(department_id=other_department.id))
        request = HistoricalRequest(company_id=company.id, user_id=other_employee.id,
                          kind="LEAVE", start="2030-01-01", end="2030-01-01")
        db.add(request)
        db.flush()
        db.add_all([
            Task(company_id=company.id, name="Synthetic task", description="", priority="LOW",
                 deadline="2030-01-01", user_id=other_employee.id, project_id=other_project.id),
            HistoricalDocument(company_id=other_company.id, request_id=request.id,
                     media="application/pdf", content=b"fixture-only"),
            Shift(company_id=company.id, user_id=other_employee.id, day="2030-01-01", kind="DAY"),
            Notification(company_id=company.id, user_id=other_employee.id, message="Synthetic"),
            Event(company_id=company.id, actor_id=other_employee.id, entity="task", entity_id=1, action="UPDATE"),
        ])
    preflight = run_backend(url, "app.tenant_preflight")
    assert preflight.returncode == 1
    assert json.loads(preflight.stdout) == {
        "fk_users_company_department": 1, "fk_users_company_manager": 1,
        "fk_projects_company_department": 1, "fk_tasks_company_user": 1, "fk_tasks_company_project": 1,
        "fk_requests_company_user": 1, "fk_documents_company_request": 1, "fk_shifts_company_user": 1,
        "fk_notifications_company_user": 1, "fk_audit_events_company_actor": 1, "ck_users_known_role": 1,
    }
    rejected = migrate("upgrade", "head", succeeds=False)
    diagnostic = (
        "Tenant integrity preflight failed: fk_users_company_department=1, "
        "fk_users_company_manager=1, fk_projects_company_department=1"
    )
    assert diagnostic in rejected.stderr
    assert employee.email not in rejected.stderr
    assert "fixture-only" not in rejected.stderr
    assert "0001" in migrate("current").stdout
    with engine.connect() as connection:
        assert connection.scalar(select(User.manager_id).where(User.id == employee.id)) == other_manager.id
        assert "uq_users_company_id_id" not in {
            key["name"] for key in inspect(connection).get_unique_constraints("users")
        }


@pytest.fixture
def legacy_links(postgres_schema, migrate, two_companies):
    """Return each synthetic child row and its counterpart's parent ID."""
    engine, _ = postgres_schema
    alpha, beta = two_companies
    company, _, _, employee, project = alpha
    other_company, other_department, other_manager, other_employee, other_project = beta
    migrate("upgrade", "0002")
    with Session(engine, expire_on_commit=False) as db, db.begin():
        request = HistoricalRequest(company_id=company.id, user_id=employee.id, kind="LEAVE",
                          start="2030-01-01", end="2030-01-01")
        other_request = HistoricalRequest(company_id=other_company.id, user_id=other_employee.id, kind="LEAVE",
                                start="2030-01-01", end="2030-01-01")
        db.add_all([request, other_request])
        db.flush()
        task = Task(company_id=company.id, name="Synthetic task", description="", priority="LOW",
                    deadline="2030-01-01", user_id=employee.id, project_id=project.id)
        document = HistoricalDocument(company_id=company.id, request_id=request.id,
                            media="application/pdf", content=b"fixture-only")
        shift = Shift(company_id=company.id, user_id=employee.id, day="2030-01-01", kind="DAY")
        notification = Notification(company_id=company.id, user_id=employee.id, message="Synthetic")
        event = Event(company_id=company.id, actor_id=employee.id, entity="task", entity_id=1, action="UPDATE")
        db.add_all([task, document, shift, notification, event])
    return (
        (employee, "department_id", other_department.id, "fk_users_company_department"),
        (employee, "manager_id", other_manager.id, "fk_users_company_manager"),
        (project, "department_id", other_department.id, "fk_projects_company_department"),
        (task, "user_id", other_employee.id, "fk_tasks_company_user"),
        (task, "project_id", other_project.id, "fk_tasks_company_project"),
        (request, "user_id", other_employee.id, "fk_requests_company_user"),
        (document, "request_id", other_request.id, "fk_documents_company_request"),
        (shift, "user_id", other_employee.id, "fk_shifts_company_user"),
        (notification, "user_id", other_employee.id, "fk_notifications_company_user"),
        (event, "actor_id", other_employee.id, "fk_audit_events_company_actor"),
    )


def row_fields(row):
    return {column.name: getattr(row, column.name) for column in row.__table__.columns if not column.primary_key}


def test_upgrade_from_0002_enforces_all_links(postgres_schema, migrate, legacy_links):
    engine, _ = postgres_schema
    migrate("upgrade", "head")
    for row, field, other_id, constraint in legacy_links:
        table = row.__table__
        fields = row_fields(row)
        if isinstance(row, HistoricalDocument):
            table = Document.__table__
            fields.pop("content")
        if isinstance(row, User):
            fields["email"] = f"{field}@example.invalid"
        for statement in (
            update(table).where(table.c.id == row.id).values({field: other_id}),
            insert(table).values({**fields, field: other_id}),
        ):
            with pytest.raises(IntegrityError) as rejected, engine.begin() as connection:
                connection.execute(statement)
            assert rejected.value.orig.diag.constraint_name == constraint
        with engine.connect() as connection:
            assert connection.scalar(select(table.c[field]).where(table.c.id == row.id)) == getattr(row, field)

    event = legacy_links[-1][0]
    with engine.begin() as connection:
        connection.execute(insert(Event).values({**row_fields(event), "actor_id": None}))
        connection.execute(update(Event).where(Event.id == event.id).values(actor_id=None))
    migrate("check")
    migrate("downgrade", "0002")
    with engine.connect() as connection:
        assert "0002" in migrate("current").stdout
        for row, field, _, constraint in legacy_links[3:]:
            keys = {fk["name"] for fk in inspect(connection).get_foreign_keys(row.__tablename__)}
            assert constraint not in keys
            assert f"{row.__tablename__}_{field}_fkey" in keys
        assert connection.scalar(select(Task.user_id)) == legacy_links[3][0].user_id
    migrate("upgrade", "head")
    migrate("check")


def test_upgrade_from_0002_aborts_atomically(postgres_schema, migrate, legacy_links):
    engine, url = postgres_schema
    with engine.begin() as connection:
        for row, field, other_id, _ in legacy_links[3:]:
            table = row.__table__
            connection.execute(update(table).where(table.c.id == row.id).values({field: other_id}))

    before = run_backend(url, "app.tenant_preflight")
    assert before.returncode == 1
    assert sum(json.loads(before.stdout).values()) == 7
    failure = migrate("upgrade", "head", succeeds=False)
    assert "Tenant integrity preflight failed: " + ", ".join(
        f"{constraint}=1" for _, _, _, constraint in legacy_links[3:]
    ) in failure.stderr
    assert "fixture-only" not in failure.stderr
    assert "0002" in migrate("current").stdout
    with engine.connect() as connection:
        assert "uq_projects_company_id_id" not in {
            key["name"] for key in inspect(connection).get_unique_constraints("projects")
        }
        for row, field, other_id, constraint in legacy_links[3:]:
            table = row.__table__
            assert connection.scalar(select(table.c[field]).where(table.c.id == row.id)) == other_id
            assert constraint not in {fk["name"] for fk in inspect(connection).get_foreign_keys(table.name)}
    after = run_backend(url, "app.tenant_preflight")
    assert after.returncode == 1 and after.stdout == before.stdout


def test_existing_unique_keys_and_non_cascading_deletes(postgres_schema, migrate, legacy_links):
    engine, _ = postgres_schema
    migrate("upgrade", "head")
    document, shift = legacy_links[6][0], legacy_links[7][0]
    for row, constraint in ((document, "documents_request_id_key"), (shift, "shifts_user_id_day_key")):
        with pytest.raises(IntegrityError) as rejected, engine.begin() as connection:
            fields = row_fields(row)
            table = row.__table__
            if isinstance(row, HistoricalDocument):
                fields.pop("content")
                table = Document.__table__
            connection.execute(insert(table).values(fields))
        assert rejected.value.orig.diag.constraint_name == constraint
    with engine.connect() as connection:
        schema = inspect(connection)
        for table, columns in (
            ("companies", ["name"]), ("users", ["email"]),
        ):
            assert columns in [key["column_names"] for key in schema.get_unique_constraints(table)]
        for link in tenant_preflight.TENANT_LINKS:
            fk = next(item for item in schema.get_foreign_keys(link.child) if item["name"] == link.name)
            assert fk["options"].get("ondelete", "NO ACTION") == "NO ACTION"
            assert fk["options"].get("onupdate", "NO ACTION") == "NO ACTION"
    with pytest.raises(IntegrityError) as rejected, engine.begin() as connection:
        connection.execute(delete(Request).where(Request.id == document.request_id))
    assert rejected.value.orig.diag.constraint_name == "fk_documents_company_request"
    with engine.connect() as connection:
        assert connection.scalar(select(Document.id).where(Document.id == document.id)) == document.id
