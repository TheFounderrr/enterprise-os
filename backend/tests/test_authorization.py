import secrets
from datetime import timedelta

import pytest
from fastapi import HTTPException
from conftest import BrowserClient
from sqlalchemy import select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Company, Department, Document, DocumentContent, Event, Notification, Project, Request, Shift, Task, User
from app.policy import DIRECTOR, EMPLOYEE, HR, MANAGER, TenantContext, authorize, visible
from test_tenant_integrity import HistoricalDepartment, HistoricalDocument, HistoricalRequest, historical_user, migrate, postgres_schema

ROLES = (DIRECTOR, HR, MANAGER, EMPLOYEE)


def test_permissions_and_visibility_default_to_deny():
    context = TenantContext(User(id=1, company_id=1, role=DIRECTOR, status="ACTIVE"), "fixture-session")
    with pytest.raises(HTTPException) as missing_action:
        authorize(context, "unregistered.read")
    assert missing_action.value.status_code == 403
    with pytest.raises(HTTPException) as missing_scope:
        visible(Event, context)
    assert missing_scope.value.status_code == 403


@pytest.fixture
def authorization_workspace(postgres_schema, migrate, monkeypatch, request):
    engine, _ = postgres_schema
    revision = getattr(request, "param", "head")
    migrate("upgrade", revision)
    # A test running by itself must not configure the application's default engine from local files.
    monkeypatch.setenv("DATABASE_URL", "sqlite://")
    monkeypatch.setenv("COOKIE_SECURE", "false")
    from app import auth
    from app.config import database
    from app.main import app
    from app.services import today

    day = today().isoformat()
    password = secrets.token_urlsafe(24)
    encoded = auth.hasher.hash(password)
    fixtures = {}
    with Session(engine, expire_on_commit=False) as db, db.begin():
        for suffix in ("alpha", "beta"):
            company = Company(name=suffix)
            db.add(company)
            db.flush()
            department_model = Department if revision == "head" else HistoricalDepartment
            dept = department_model(company_id=company.id, name=f"Department-{suffix}")
            db.add(dept)
            db.flush()
            project = Project(company_id=company.id, department_id=dept.id, name=f"Project-{suffix}",
                              description="", deadline=day)
            db.add(project)
            db.flush()
            accounts = {}
            for role in ROLES:
                manager_id = accounts[MANAGER]["user"].id if role == EMPLOYEE else None
                fields = dict(company_id=company.id, department_id=dept.id, manager_id=manager_id,
                              name=f"{role}-{suffix}", role=role, password=encoded,
                              email=f"{role.lower()}.{suffix}@example.com")
                if revision == "head":
                    user = User(**fields)
                    db.add(user)
                    db.flush()
                else:
                    user = historical_user(db, **fields)
                task = Task(company_id=company.id, project_id=project.id, user_id=user.id,
                            name=f"Task-{role}-{suffix}", description="", priority="LOW", deadline=day)
                request_model = Request if revision == "head" else HistoricalRequest
                sick = request_model(company_id=company.id, user_id=user.id, kind="SICK", start=day,
                               end=day, status="APPROVED")
                leave_day = (today() + timedelta(days=2)).isoformat()
                leave = request_model(company_id=company.id, user_id=user.id, kind="LEAVE", subtype="UNPAID",
                                start=leave_day, end=leave_day)
                note = Notification(company_id=company.id, user_id=user.id, message=f"Note-{role}-{suffix}")
                shift = Shift(company_id=company.id, user_id=user.id, day=day, kind="DAY")
                db.add_all([task, sick, leave, note, shift])
                db.flush()
                attachment = dict(company_id=company.id, request_id=sick.id, media="application/pdf")
                if revision == "head":
                    document = Document(**attachment, state="AVAILABLE")
                    db.add(document)
                    db.flush()
                    db.add(DocumentContent(company_id=company.id, document_id=document.id, content=b"fixture"))
                else:
                    db.add(HistoricalDocument(**attachment, content=b"fixture"))
                db.add(Event(company_id=company.id, actor_id=user.id, entity="task", entity_id=task.id,
                             action="COMMENT", detail={"text": f"History-{role}-{suffix}"}))
                accounts[role] = {"user": user, "task": task.id, "request": sick.id, "leave": leave.id,
                                  "note": note.id, "shift": shift.id}
            fixtures[suffix] = {"department": dept.id, "project": project.id, "accounts": accounts}

    def override():
        with Session(engine, expire_on_commit=False) as db:
            yield db

    monkeypatch.setitem(app.dependency_overrides, database, override)
    return app, fixtures, password, day


@pytest.mark.parametrize("role", ROLES)
def test_tenant_authorization_matrix(authorization_workspace, role):
    app, fixtures, password, day = authorization_workspace
    alpha, beta = fixtures["alpha"], fixtures["beta"]
    ours, theirs = alpha["accounts"], beta["accounts"]
    actor, foreign = ours[role], theirs[role]
    user = actor["user"]
    team = ROLES if role in (DIRECTOR, HR) else (MANAGER, EMPLOYEE) if role == MANAGER else (EMPLOYEE,)
    request_roles = ROLES if role == HR else (role,)
    with BrowserClient(app) as client:
        assert client.post("/api/auth/login", json={"email": user.email, "password": password}).status_code == 200
        assert client.get("/api/me", params={"company_id": foreign["user"].company_id}).json()["id"] == user.id
        assert client.patch("/api/me", json={"phone": "fixture"}).status_code == 200

        def expect_list(path, ids):
            response = client.get(path)
            assert response.status_code == 200
            assert {row["id"] for row in response.json()} == set(ids)

        expect_list("/api/departments", [alpha["department"]])
        expect_list("/api/employees", [ours[key]["user"].id for key in team])
        expect_list("/api/projects", [alpha["project"]])
        expect_list("/api/tasks", [ours[key]["task"] for key in team])
        expect_list("/api/requests", [ours[key][field] for key in request_roles for field in ("request", "leave")])
        expect_list("/api/notifications", [actor["note"]])
        assert client.patch(f'/api/notifications/{actor["note"]}').status_code == 200

        for path in (
            f'/api/projects/{beta["project"]}', f'/api/tasks/{foreign["task"]}',
            f'/api/requests/{foreign["request"]}', f'/api/requests/{foreign["request"]}/document',
        ):
            assert client.get(path).status_code == 404
        assert client.patch(f'/api/notifications/{foreign["note"]}').status_code == 404
        assert client.post(f'/api/tasks/{foreign["task"]}/comments', json={"text": "fixture"}).status_code == 404
        assert client.patch(f'/api/tasks/{foreign["task"]}', json={"status": "IN_PROGRESS"}).status_code == (
            403 if role == HR else 404
        )
        assert client.get("/api/overview", params={"department": beta["department"]}).status_code == 404
        overview = client.get("/api/overview")
        assert overview.status_code == 200
        assert overview.json()["counts"]["employees"] == len(team)
        assert overview.json()["counts"]["pending"] == (len(ROLES) if role in (HR, DIRECTOR) else 1)
        assert "-beta" not in overview.text
        nested = client.get(f'/api/projects/{alpha["project"]}').json()["tasks"]
        assert {item["id"] for item in nested} == {ours[key]["task"] for key in team}
        calendar = client.get("/api/schedule", params={"start": day, "end": day}).json()
        assert {item["id"] for item in calendar["shifts"]} == {ours[key]["shift"] for key in team}
        if role in (MANAGER, EMPLOYEE):
            assert all("kind" not in item for item in calendar["absences"] if item["user_id"] != user.id)
        history = client.get(f'/api/tasks/{actor["task"]}').json()["history"]
        assert history[0]["detail"]["text"] == f"History-{role}-alpha"
        assert client.get(f'/api/requests/{actor["request"]}/document').status_code == 200
        peer = ours[EMPLOYEE] if role != EMPLOYEE else ours[HR]
        assert client.patch(f'/api/notifications/{peer["note"]}').status_code == 404
        assert client.get(f'/api/requests/{actor["request"]}').json()["document"] is True
        assert client.get(f'/api/requests/{peer["request"]}/document').status_code == (200 if role == HR else 404)
        assert client.post(f'/api/requests/{foreign["leave"]}/decision', json={"status": "APPROVED"}).status_code == (
            404 if role == HR else 403
        )
        assert client.post(f'/api/requests/{peer["leave"]}/decision', json={"status": "APPROVED"}).status_code == (
            200 if role == HR else 403
        )
        assert client.post(f'/api/requests/{actor["leave"]}/decision', json={"status": "APPROVED"}).status_code == 403
        assert client.put("/api/schedule", json={"user_id": user.id, "day": day, "kind": "DAY"}).status_code == (
            403 if role == EMPLOYEE else 200
        )
        assert client.put("/api/schedule", json={"user_id": foreign["user"].id, "day": day, "kind": "DAY"}).status_code == (
            403 if role == EMPLOYEE else 404
        )
        assert client.get(f'/api/employees/{foreign["user"].id}/edit').status_code == (
            404 if role in (DIRECTOR, HR) else 403
        )
        assert client.get(f'/api/employees/{user.id}/edit').status_code == 403
        employee = {"name": "Created employee", "email": "created@example.com", "role": EMPLOYEE,
                    "department_id": beta["department"], "position": "Synthetic"}
        people_admin = role in (DIRECTOR, HR)
        assert client.post("/api/employees", json={**employee, "password": password}).status_code == (
            404 if people_admin else 403
        )
        employee["department_id"] = alpha["department"]
        assert client.post("/api/employees", json={**employee, "password": password}).status_code == (
            201 if people_admin else 403
        )
        assert client.patch(f'/api/employees/{foreign["user"].id}', json=employee).status_code == (
            404 if people_admin else 403
        )
        if people_admin:
            target = ours[EMPLOYEE]["user"]
            assert client.get(f"/api/employees/{target.id}/edit").status_code == 200
            assert client.patch(f"/api/employees/{target.id}", json={**employee, "email": target.email}).status_code == 200
        assert client.post("/api/departments", json={"name": "Created department"}).status_code == (
            201 if role in (DIRECTOR, HR) else 403
        )
        project = {"name": "Created project", "deadline": day, "department_id": beta["department"]}
        assert client.post("/api/projects", json=project).status_code == (404 if role == DIRECTOR else 403)
        project["department_id"] = alpha["department"]
        assert client.post("/api/projects", json=project).status_code == (201 if role == DIRECTOR else 403)
        task = {"name": "Created task", "deadline": day, "priority": "LOW",
                "user_id": user.id, "project_id": beta["project"]}
        assert client.post("/api/tasks", json=task).status_code == (404 if role in (DIRECTOR, MANAGER) else 403)
        task["project_id"] = alpha["project"]
        assert client.post("/api/tasks", json=task).status_code == (201 if role in (DIRECTOR, MANAGER) else 403)
        assert client.patch(f'/api/tasks/{actor["task"]}', json={"status": "IN_PROGRESS"}).status_code == (
            403 if role == HR else 200
        )
        assert client.post(f'/api/tasks/{actor["task"]}/comments', json={"text": "fixture"}).status_code == 201
        new_day = (ours[role]["user"].created_at.date() + timedelta(days=4)).isoformat()
        leave = {"kind": "LEAVE", "subtype": "UNPAID", "start": new_day, "end": new_day}
        assert client.post(f'/api/requests/{foreign["leave"]}/resubmit', data=leave).status_code == 404
        assert client.post("/api/requests", data=leave).status_code == 201


def test_unknown_role_has_no_business_access(authorization_workspace, postgres_schema):
    from app.auth import cookie, issue

    app, fixtures, password, _ = authorization_workspace
    engine, _ = postgres_schema
    employee = fixtures["alpha"]["accounts"][EMPLOYEE]["user"]
    with Session(engine) as db, db.begin():
        db.execute(text("ALTER TABLE users DROP CONSTRAINT ck_users_known_role"))
        account = db.get(User, employee.id)
        account.role = "UNKNOWN"
        token = issue(db, account, 60, "login")
    with BrowserClient(app) as client:
        assert client.get("/api/employees").status_code == 401
        client.cookies.set(cookie, token)
        for path in ("/api/me", "/api/employees", "/api/overview", "/api/projects", "/api/requests"):
            assert client.get(path).status_code == 403
        response = client.post("/api/auth/login", json={"email": employee.email, "password": password})
        assert response.status_code == 403
        assert "set-cookie" not in response.headers


@pytest.mark.parametrize("authorization_workspace", ["0003"], indirect=True)
def test_role_constraint_upgrade_and_rollback(authorization_workspace, postgres_schema, migrate):
    _, fixtures, _, _ = authorization_workspace
    engine, _ = postgres_schema
    employee = fixtures["alpha"]["accounts"][EMPLOYEE]["user"]
    change = update(User).where(User.id == employee.id)
    with engine.begin() as db:
        db.execute(change.values(role="UNKNOWN"))
    rejected = migrate("upgrade", "head", succeeds=False)
    assert "Role preflight failed: ck_users_known_role=1" in rejected.stderr
    assert employee.email not in rejected.stderr
    assert "0003" in migrate("current").stdout
    # Only the synthetic fixture is repaired here, explicitly, to exercise a clean retry.
    with engine.begin() as db:
        assert db.scalar(select(User.role).where(User.id == employee.id)) == "UNKNOWN"
        db.execute(change.values(role=EMPLOYEE))
    migrate("upgrade", "head")
    with engine.connect() as db:
        assert set(db.scalars(select(User.role))) == set(ROLES)
    with pytest.raises(IntegrityError) as failure, engine.begin() as db:
        db.execute(change.values(role="UNKNOWN"))
    assert failure.value.orig.diag.constraint_name == "ck_users_known_role"
    migrate("downgrade", "0003")
    migrate("upgrade", "head")
    migrate("check")
