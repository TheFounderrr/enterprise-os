import os
import secrets
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from datetime import date, timedelta
from unittest.mock import Mock

import pytest
from conftest import BrowserClient, synthetic_pdf
from fastapi.testclient import TestClient

from app import documents, health
from app.auth import digest, hasher, issue
from app.config import database
from app.main import app
from app.models import Attempt, Base, Company, Department, DepartmentParentChange, Document, DocumentContent, LeaveEntitlement, LeaveSettings, Project, Request, SecurityEvent, Session, User, now
from app.security_retention import expire_documents
from app.services import today
from sqlalchemy import create_engine, delete, event, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import sessionmaker

password = secrets.token_urlsafe(24)


@pytest.fixture(scope="module")
def workspace(tmp_path_factory):
    postgres_url = os.environ.get("ENTERPRISE_TEST_DATABASE_URL")
    if postgres_url:
        engine = create_engine(postgres_url)
        if engine.dialect.name != "postgresql" or engine.url.database != "enterprise_test":
            pytest.fail("Integration tests require a disposable PostgreSQL database named enterprise_test.")
    else:
        path = tmp_path_factory.mktemp("db") / "test.db"
        engine = create_engine(f"sqlite:///{path}")
        Base.metadata.create_all(engine)
    sessions = sessionmaker(engine, expire_on_commit=False)
    with sessions.begin() as db:
        if postgres_url and db.scalar(select(Company.id).limit(1)) is not None:
            pytest.fail("Use a fresh migrated enterprise_test database for each integration test run.")
        a, b = Company(name="A"), Company(name="B")
        db.add_all([a, b])
        db.flush()
        dept = Department(company_id=a.id, name="Operations")
        db.add(dept)
        db.flush()
        encoded = hasher.hash(password)
        ids = {"department": dept.id}
        for login, role, company in [("director", "DIRECTOR", a), ("hr", "HR", a),
                                      ("manager", "MANAGER", a), ("staff", "EMPLOYEE", a),
                                      ("peer", "EMPLOYEE", a), ("other", "HR", b)]:
            user = User(company_id=company.id, name=login, email=f"{login}@demo.example", role=role,
                        password=encoded, department_id=dept.id if company == a else None,
                        manager_id=ids.get("manager") if login == "staff" else None)
            db.add(user)
            db.flush()
            ids[login] = user.id
            for year in (today().year, today().year + 1):
                db.add(LeaveEntitlement(company_id=company.id, user_id=user.id, year=year, days=24))
        project = Project(company_id=a.id, name="Project", description="", department_id=dept.id,
                          deadline=(today() + timedelta(days=10)).isoformat())
        db.add(project)
        db.flush()
        ids["project"] = project.id

    def override():
        with sessions() as db:
            yield db

    app.dependency_overrides[database] = override
    yield ids, sessions
    app.dependency_overrides.clear()
    engine.dispose()


def client(role=None):
    session = BrowserClient(app)
    if role:
        response = session.post("/api/auth/login", json={"email": f"{role}@demo.example", "password": password})
        assert response.status_code == 200, response.text
    return session


@pytest.fixture(autouse=True)
def isolate_browser_login_throttle(workspace):
    # Independent scenarios share a database and TestClient's default peer.
    _, sessions = workspace
    with sessions.begin() as db:
        db.execute(delete(Attempt).where(Attempt.id == digest("login:testclient")))


def test_health(workspace, monkeypatch):
    _, sessions = workspace
    engine = sessions.kw["bind"]
    monkeypatch.setattr(health, "engine", engine)
    anonymous = client()
    assert anonymous.get("/api/health").json() == {"ok": True}
    assert anonymous.get("/api/health/live").json() == {"ok": True}
    response = anonymous.get("/api/health/ready")
    if engine.dialect.name == "postgresql":
        assert response.status_code == 200
        assert response.json() == {"ok": True}
        monkeypatch.setattr(health, "schema_heads", lambda: {"different_revision"})
        response = anonymous.get("/api/health/ready")
    assert response.status_code == 503
    assert response.json() == {"ok": False}
    offline = Mock()
    offline.connect.side_effect = OperationalError(None, None, RuntimeError("Database offline"))
    monkeypatch.setattr(health, "engine", offline)
    assert anonymous.get("/api/health/live").status_code == 200
    response = anonymous.get("/api/health/ready")
    assert response.status_code == 503
    assert response.json() == {"ok": False}


def test_auth_and_origin(workspace):
    anonymous = client()
    assert anonymous.get("/api/me").status_code == 401
    assert anonymous.post("/api/auth/login", json={"email": "nobody@demo.example", "password": "wrong"}).status_code == 401
    staff = client("staff")
    assert staff.get("/api/me").json()["role"] == "EMPLOYEE"
    assert staff.patch("/api/me", headers={"Origin": "https://elsewhere.example"}, json={"phone": "100"}).status_code == 403
    assert staff.post("/api/auth/logout").status_code == 200
    assert staff.get("/api/me").status_code == 401


def test_browser_csrf_survives_real_login_rotation_and_logout(workspace):
    with client() as browser:
        boot = {"X-CSRF-Bootstrap": "1"}
        old = browser.get("/api/auth/csrf", headers=boot).json()["token"]
        login = browser.post("/api/auth/login", json={"email": "director@demo.example", "password": password})
        session = login.headers["set-cookie"]
        assert "enterprise_session=" in session and "Max-Age=28800" in session
        assert "HttpOnly" in session and "Path=/api" in session and "Secure" not in session
        headers = {"Origin": "http://localhost:3000", "X-CSRF-Token": old}
        assert TestClient.request(browser, "PATCH", "/api/me", headers=headers, json={"phone": ""}).status_code == 403
        assert browser.patch("/api/me", json={"phone": ""}).status_code == 200
        signed_in = browser.get("/api/auth/csrf", headers=boot).json()["token"]
        logout = browser.post("/api/auth/logout")
        assert logout.status_code == 200
        assert any(cookie.startswith("enterprise_session=") and "Max-Age=0" in cookie
                   for cookie in logout.headers.get_list("set-cookie"))
        headers["X-CSRF-Token"] = signed_in
        assert TestClient.request(browser, "POST", "/api/auth/logout", headers=headers).status_code == 403


@pytest.mark.parametrize("environment", ["production", "demo"])
def test_hosted_profiles_disable_medical_uploads(workspace, monkeypatch, environment):
    from dataclasses import replace

    from app import main

    monkeypatch.setattr(main, "security", replace(main.security, environment=environment))
    monkeypatch.setattr(documents, "scan", lambda _: pytest.fail("Hosted upload reached the scanner."))
    with client("director") as browser:
        day = today().isoformat()
        form = {"kind": "SICK", "start": day, "end": day}
        for path in ("/api/requests", "/api/requests/1/resubmit"):
            response = browser.post(path, data=form, files={"file": ("synthetic.pdf", b"%PDF-example",
                                                                    "application/pdf")})
            assert response.status_code == 403


def test_demo_download_denied_before_document_lookup(workspace, monkeypatch):
    from dataclasses import replace
    from app import main

    monkeypatch.setattr(main, "security", replace(main.security, environment="demo"))
    monkeypatch.setattr(documents, "document_query", lambda *args: pytest.fail("Demo accessed medical data."))
    with client("staff") as browser:
        assert browser.get("/api/requests/1/document").status_code == 404


def test_employees_and_tasks(workspace):
    ids, _ = workspace
    director, manager, staff, other = [client(role) for role in ("director", "manager", "staff", "other")]
    assert director.get("/api/overview").json()["counts"]["employees"] == 5
    assert staff.post("/api/departments", json={"name":"New Department"}).status_code == 403
    department = director.post("/api/departments", json={"name":"New Department"})
    assert department.status_code == 201
    assert department.json() in director.get("/api/departments").json()
    assert department.json() not in other.get("/api/departments").json()
    fields = dict(email="new@demo.example", name="New Staff", role="EMPLOYEE", password=password,
                  department_id=ids["department"], manager_id=ids["manager"], position="Engineer")
    assert staff.post("/api/employees", json=fields).status_code == 403
    assert director.post("/api/employees", json=fields).status_code == 201
    assert other.get(f"/api/projects/{ids['project']}").status_code == 404
    data = dict(name="Check", deadline=today().isoformat(), priority="HIGH",
                project_id=ids["project"], user_id=ids["peer"])
    assert manager.post("/api/tasks", json=data).status_code == 404
    data["user_id"] = ids["staff"]
    result = manager.post("/api/tasks", json=data)
    assert result.status_code == 201, result.text
    key = result.json()["id"]
    for _ in range(2):
        assert staff.post("/api/notifications/deadlines").status_code == 200
    notes = staff.get("/api/notifications").json()
    assert sum(item["message"].startswith("Скоро срок задачи") for item in notes) == 1
    assert staff.patch(f"/api/tasks/{key}", json={"status":"COMPLETED"}).status_code == 200
    assert staff.post(f"/api/tasks/{key}/comments", json={"text":"Ready"}).status_code == 201
    assert len(staff.get(f"/api/tasks/{key}").json()["history"]) == 3
    assert other.get(f"/api/tasks/{key}").status_code == 404
    notification = staff.get("/api/notifications").json()[0]
    assert staff.patch(f"/api/notifications/{notification['id']}").status_code == 200


def test_request_workflow_and_private_documents(workspace, monkeypatch):
    monkeypatch.setattr(documents, "scan", lambda content: None)
    staff, peer, hr, director, manager, other = [client(role) for role in
                                                  ("staff", "peer", "hr", "director", "manager", "other")]
    day = today()
    data = {"kind":"LEAVE", "start":day.isoformat(), "end":(day+timedelta(days=1)).isoformat()}
    result = staff.post("/api/requests", data=data)
    assert result.status_code == 201, result.text
    key = result.json()["id"]
    assert manager.post(f"/api/requests/{key}/decision", json={"status":"APPROVED"}).status_code == 403
    assert hr.post(f"/api/requests/{key}/decision", json={"status":"APPROVED"}).status_code == 409
    assert hr.post(f"/api/requests/{key}/decision", json={"status":"RETURNED"},
                   headers={"X-Request-Revision": "1"}).status_code == 422
    assert hr.post(f"/api/requests/{key}/decision", json={"status":"RETURNED","reason":"Проверьте даты"},
                   headers={"X-Request-Revision": "1"}).status_code == 200
    assert staff.post(f"/api/requests/{key}/resubmit", data=data,
                      headers={"X-Request-Revision": "2"}).status_code == 200
    assert hr.post(f"/api/requests/{key}/decision", json={"status":"APPROVED"},
                   headers={"X-Request-Revision": "3"}).status_code == 200
    assert staff.get(f"/api/requests/{key}").json()["status"] == "APPROVED"
    assert staff.get("/api/me").json()["leave_days"] == 22
    ids, sessions = workspace
    with sessions.begin() as db:
        applicant = db.get(User, ids["staff"])
        conflicting = Request(company_id=applicant.company_id, user_id=applicant.id, kind="LEAVE",
                              subtype="UNPAID", start=data["start"], end=data["end"])
        db.add(conflicting)
        db.flush()
        conflict_id = conflicting.id
    assert hr.post(f"/api/requests/{conflict_id}/decision", json={"status":"APPROVED"}).status_code == 409
    assert hr.post(f"/api/requests/{conflict_id}/decision",
                   json={"status":"REJECTED","reason":"Overlapping approved leave"}).status_code == 200
    reviews = staff.get(f"/api/requests/{key}").json()["reviews"]
    assert [review["outcome"] for review in reviews] == ["RETURNED", "APPROVED"]
    assert reviews[0]["reason"] == "Проверьте даты"
    for account in ("manager", "director", "other"):
        outsider = client(account)
        assert outsider.get(f"/api/requests/{key}").status_code == 404
        if account != "other":
            assert outsider.get("/api/leave/review-queue").status_code == 403
        else:
            assert outsider.get("/api/leave/review-queue").json()["items"] == []
    sick = {"kind":"SICK", "start":(day+timedelta(days=3)).isoformat(), "end":(day+timedelta(days=4)).isoformat()}
    invalid = staff.post("/api/requests", data=sick, files={"file":("bad.pdf",b"<html>","application/pdf")})
    assert invalid.status_code == 415
    content = synthetic_pdf()
    valid = staff.post("/api/requests", data=sick, files={"file":("../../private.pdf",content,"application/pdf")})
    assert valid.status_code == 201, valid.text
    sick_id = valid.json()["id"]
    path = f"/api/requests/{sick_id}/document"
    for viewer in (peer,director,manager,other):
        assert viewer.get(path).status_code == 404
    for viewer in (staff,hr):
        response = viewer.get(path)
        assert response.content == content
        assert response.headers["content-disposition"] == 'attachment; filename="document.pdf"'
    assert hr.post(f"/api/requests/{sick_id}/decision", json={"status":"APPROVED"}).status_code == 200
    calendar = manager.get("/api/schedule", params={"start":sick["start"],"end":sick["end"]}).json()
    assert len(calendar["absences"]) == 1 and "kind" not in calendar["absences"][0]


def test_invalid_leave_timezone_does_not_break_workspace(workspace):
    ids, sessions = workspace
    staff = client("staff")
    with sessions.begin() as db:
        company_id = db.get(User, ids["staff"]).company_id
        db.add(LeaveSettings(company_id=company_id, timezone="Invalid/Zone"))
    try:
        profile = staff.get("/api/me")
        assert profile.status_code == 200 and profile.json()["leave_days"] is None
        assert staff.get("/api/leave/balance").status_code == 503
        assert staff.get(f"/api/leave/balance?year={today().year}").status_code == 200
    finally:
        with sessions.begin() as db:
            db.delete(db.get(LeaveSettings, company_id))


def test_entitlement_administration_and_single_hr(workspace):
    ids, sessions = workspace
    year = today().year + 2
    endpoint = f"/api/employees/{ids['staff']}/leave-entitlements/{year}"
    payload = {"days": 8, "reason": "Synthetic pilot entitlement evidence"}
    for role in ("staff", "director", "manager"):
        assert client(role).post(endpoint, json=payload).status_code == 403
    assert client("other").post(endpoint, json=payload).status_code == 404
    hr = client("hr")
    assert hr.post(f"/api/employees/{ids['hr']}/leave-entitlements/{year}", json=payload).status_code == 403
    assert hr.post(endpoint, json={**payload, "reason": "   "}).status_code == 422
    result = hr.post(endpoint, json=payload)
    assert result.status_code == 201
    assert result.json()["remaining"] == 8
    assert hr.post(endpoint, json=payload).status_code == 409
    assert client("staff").get(f"/api/leave/balance?year={year}").json()["remaining"] == 8
    with sessions() as db:
        event = db.scalar(select(SecurityEvent).where(SecurityEvent.event_type == "LEAVE_ENTITLEMENT_ESTABLISHED"))
        assert event.actor_id == ids["hr"] and event.resource_id == ids["staff"]
    assert payload["reason"] not in client("director").get("/api/security/audit").text
    day = today().isoformat()
    response = hr.post("/api/requests", data={"kind": "LEAVE", "start": day, "end": day})
    assert response.status_code == 201
    key = response.json()["id"]
    detail = hr.get(f"/api/requests/{key}").json()
    assert detail["reviewer_required"]
    assert key not in {row["id"] for row in hr.get("/api/leave/review-queue").json()["items"]}
    assert hr.post(f"/api/requests/{key}/decision", json={"status": "APPROVED"},
                   headers={"X-Request-Revision": "1"}).status_code == 403


def test_role_overviews_use_visible_records(workspace):
    ids, _ = workspace
    director, hr, manager, staff, other = [client(role) for role in
                                            ("director", "hr", "manager", "staff", "other")]
    day = today().isoformat()
    filtered = director.get("/api/overview", params={"start": day, "end": day,
                                                     "department": ids["department"]}).json()
    assert [d["id"] for d in filtered["department_stats"]] == [ids["department"]]
    assert filtered["counts"]["planned"] == sum(row["planned"] for row in filtered["trend"])
    assert "activity" in filtered and "absences" not in filtered
    assert director.get("/api/overview", params={"start": "2026-10-02", "end": "2026-10-01"}).status_code == 422
    hr_data = hr.get("/api/overview").json()
    assert {"department_stats", "staff_status", "absences"} <= set(hr_data)
    assert "activity" not in hr_data
    manager_data = manager.get("/api/overview").json()
    team_ids = {row["id"] for row in manager_data["workload"]}
    assert {ids["manager"], ids["staff"]} <= team_ids
    assert ids["peer"] not in team_ids and ids["other"] not in team_ids
    assert team_ids == {p["id"] for p in manager.get("/api/employees").json()}
    assert all("kind" not in row or row["user_id"] == ids["manager"] for row in manager_data["absences"])
    staff_data = staff.get("/api/overview").json()
    assert staff_data["counts"]["employees"] == 1 and "workload" not in staff_data
    assert all(row["user_id"] == ids["staff"] for row in staff_data["tasks"])
    assert other.get("/api/projects").json() == []


def test_project_profile_and_schedule(workspace):
    ids, _ = workspace
    director, manager, staff = [client(role) for role in ("director", "manager", "staff")]
    day = (today() + timedelta(days=8)).isoformat()
    project = {"name": "New project", "department_id": ids["department"], "deadline": day}
    assert manager.post("/api/projects", json=project).status_code == 403
    result = director.post("/api/projects", json=project)
    assert result.status_code == 201
    assert director.get(f"/api/projects/{result.json()['id']}").json()["progress"] == 0
    shift = {"user_id": ids["peer"], "day": day, "kind": "DAY"}
    assert manager.put("/api/schedule", json=shift).status_code == 404
    shift["user_id"] = ids["staff"]
    assert manager.put("/api/schedule", json=shift).status_code == 200
    assert staff.get("/api/schedule", params={"start": day, "end": day}).json()["shifts"][0]["kind"] == "DAY"
    assert staff.patch("/api/me", json={"phone": "100"}).status_code == 200
    assert staff.get("/api/me").json()["phone"] == "100"


def test_session_expiry_and_one_time_password_reset(workspace):
    ids, sessions = workspace
    staff = client("staff")
    session = staff.cookies.get("enterprise_session")
    with sessions.begin() as db:
        db.get(Session, digest(session)).expires = 0
    assert staff.get("/api/me").status_code == 401
    peer = client("peer")
    with sessions.begin() as db:
        token = issue(db, db.get(User, ids["peer"]), 1800, "reset")
    data = {"token": token, "password": password + "-updated"}
    assert peer.post("/api/auth/reset", json=data).status_code == 200
    assert peer.get("/api/me").status_code == 401
    assert peer.post("/api/auth/reset", json=data).status_code == 400
    assert peer.post("/api/auth/login", json={"email":"peer@demo.example", "password":data["password"]}).status_code == 200


def upload(browser, day, content, media="application/pdf"):
    return browser.post("/api/requests", data={"kind": "SICK", "start": day, "end": day},
                        files={"file": ("private-name.pdf", content, media)})


def test_document_screening_fails_closed(workspace, monkeypatch):
    monkeypatch.delenv("CLAMD_LOCAL_PORT", raising=False)
    day = (date.today() + timedelta(days=45)).isoformat()
    _, sessions = workspace
    with client("staff") as employee:
        assert upload(employee, day, b"text", "text/plain").status_code == 415
        malformed = upload(employee, day, b"%PDF-1.7\n%%EOF\n")
        assert malformed.status_code == 415
        response = upload(employee, day, synthetic_pdf())
        assert response.status_code == 503
        assert "private-name" not in response.text
    with sessions() as db:
        assert db.scalar(select(Request.id).where(Request.start == day)) is None
        events = list(db.scalars(select(SecurityEvent).where(SecurityEvent.request_id ==
                                                             response.headers["x-request-id"])))
        assert {row.event_type for row in events} == {"DOCUMENT_UPLOAD", "DOCUMENT_VALIDATION"}
        assert {row.outcome for row in events} == {"ERROR"}


def test_document_retention_and_audit_privacy(workspace, monkeypatch):
    monkeypatch.setattr(documents, "scan", lambda content: None)
    day = (date.today() + timedelta(days=53)).isoformat()
    ids, sessions = workspace
    with client("staff") as owner, client("director") as director, client("hr") as hr:
        submitted = upload(owner, day, synthetic_pdf())
        assert submitted.status_code == 201
        key = submitted.json()["id"]
        endpoint = f"/api/requests/{key}/document"
        assert director.get(endpoint).status_code == 404
        assert hr.get(endpoint).headers["cache-control"] == "no-store"
        assert hr.get("/api/security/audit").status_code == 403
        page = director.get("/api/security/audit?limit=1").json()
        assert len(page["items"]) == 1 and page["next_before"]
        next_page = director.get(f'/api/security/audit?before={page["next_before"]}&limit=1').json()
        assert next_page["items"][0]["id"] < page["items"][0]["id"]
        assert all(row["resource_type"] != "DOCUMENT"
                   for row in director.get("/api/security/audit?limit=100").json()["items"])
        cutoff = now() - timedelta(days=365)
        with sessions.begin() as db:
            request = db.get(Request, key)
            metadata = db.scalar(select(Document).where(Document.request_id == key))
            company_id, document_id = metadata.company_id, metadata.id
            request.status = "APPROVED"
            metadata.updated_at = request.updated_at = cutoff - timedelta(days=1)
        with sessions.begin() as db:
            other_company = db.scalar(select(Company.id).where(Company.id != company_id))
            assert expire_documents(db, other_company, cutoff, 10, True) == 0
            assert expire_documents(db, company_id, cutoff, 10, False) == 1
            assert db.get(DocumentContent, (company_id, document_id)) is not None
            assert expire_documents(db, company_id, cutoff, 10, True) == 1
        with sessions.begin() as db:
            assert expire_documents(db, company_id, cutoff, 10, True) == 0
            assert db.get(DocumentContent, (company_id, document_id)) is None
            assert db.scalar(select(SecurityEvent.id).where(
                SecurityEvent.event_type == "DOCUMENT_DELETED", SecurityEvent.resource_id == document_id,
            ))
        assert owner.get(endpoint).status_code == 404
        detail = owner.get(f"/api/requests/{key}").json()
        assert detail["document"] is False and detail["document_state"] == "DELETED"


def test_audit_failure_rolls_back_document_submission(workspace, monkeypatch):
    monkeypatch.setattr(documents, "scan", lambda content: None)
    _, sessions = workspace
    day = (date.today() + timedelta(days=67)).isoformat()

    def fail_document_event(db, *_):
        if any(isinstance(row, SecurityEvent) and row.event_type == "DOCUMENT_VALIDATION" for row in db.new):
            raise RuntimeError("synthetic persistence failure")

    with client("staff") as owner:
        event.listen(sessions.class_, "before_flush", fail_document_event)
        try:
            response = upload(owner, day, synthetic_pdf())
            assert response.status_code == 500
        finally:
            event.remove(sessions.class_, "before_flush", fail_document_event)
    with sessions() as db:
        assert db.scalar(select(Request.id).where(Request.start == day)) is None


def test_audit_credentials_are_redacted_and_tenant_scoped(workspace):
    ids, sessions = workspace
    marker = secrets.token_urlsafe(24)
    with client() as anonymous:
        rejected = anonymous.post("/api/auth/login", headers={"X-Request-ID": marker},
                                  json={"email": "staff@demo.example", "password": marker})
        assert rejected.status_code == 401
    with sessions.begin() as db:
        failed = db.scalar(select(SecurityEvent).where(SecurityEvent.request_id ==
                                                       rejected.headers["x-request-id"]))
        assert failed.outcome == "DENIED" and failed.actor_id is None and failed.company_id is None
        assert marker not in rejected.headers["x-request-id"] and marker not in rejected.text
    with client("other"), client("director") as director:
        audit_log = director.get("/api/security/audit?limit=100").json()["items"]
        assert audit_log
        assert all(row["actor_id"] != ids["other"] and row["request_id"] != failed.request_id for row in audit_log)

def test_workflow_roles_archive_and_authorization_parity(workspace):
    ids, sessions = workspace
    director, hr, manager, staff, outside = [client(role) for role in ("director", "hr", "manager", "staff", "other")]
    graph = "/api/organization/departments"
    old = "/api/departments"
    directory = "/api/directory"
    assert director.post("/api/projects", json={"name": "Archive dependency", "department_id": ids["department"],
                                                "deadline": "2030-01-01"}).status_code == 201
    parity_paths = ("/api/projects", "/api/tasks", "/api/schedule?start=2030-01-01&end=2030-01-02",
                    "/api/requests", "/api/leave/balance?year=2030")
    actors = (director, hr, manager, staff, outside)
    before = [[(response.status_code, response.json()) for path in parity_paths
               if (response := account.get(path)) is not None] for account in actors]
    root = hr.post(old, json={"name": "Division"}).json()
    assert director.post(old, json={"name": "  DIVISION "}).status_code == 409
    assert hr.post(old, json={"name": "Child", "parent_id": root["id"]}).status_code == 403
    child = director.post(old, json={"name": "Division", "parent_id": root["id"]}).json()
    assert director.get(graph, params={"parent_id": root["id"]}).json()["items"][0]["id"] == child["id"]
    assert staff.get(graph, params={"parent_id": root["id"]}).status_code == 404
    assert outside.patch(f"{graph}/{root['id']}", json={"name": "Forbidden", "revision": 1}).status_code == 404
    assert manager.post(old, json={"name": "Forbidden"}).status_code == 403
    assert staff.get(f"{directory}/{ids['peer']}").status_code == 404
    assert manager.get(f"{directory}/{ids['peer']}").status_code == 404
    assert manager.get(f"{directory}/{ids['staff']}").status_code == 200
    assert staff.get(directory).json()["items"][0]["manager_id"] is None
    assert director.get(directory, params={"limit": 1}).json()["next_cursor"] is not None
    structure = f"{graph}/{root['id']}"
    move = {"action": "reparent", "parent_id": child["id"], "revision": 1}
    archive = {"action": "archive", "revision": 1}
    assert director.post(structure + "/preview", json=move).json()["blockers"] == ["cycle"]
    assert director.post(structure + "/structure", json=move).status_code == 409
    assert hr.post(structure + "/structure", json=archive).status_code == 403
    assert director.post(structure + "/preview", json=archive).json()["blockers"] == ["active_children"]
    assert director.post(f"{graph}/{child['id']}/structure", json=archive).status_code == 200
    assert director.post(structure + "/structure", json=archive).status_code == 200
    assert director.post(old, json={"name": "division"}).status_code == 201
    assert director.patch(structure, json={"name": "Archived", "revision": 1}).status_code == 409
    assert director.post(old, json={"name": "Blocked", "parent_id": root["id"]}).status_code == 409
    original_archive = director.post(f"{graph}/{ids['department']}/preview", json=archive).json()
    assert {"active_or_unresolved_accounts", "projects"} <= set(original_archive["blockers"])
    destination = director.post(old, json={"name": "New parent"}).json()["id"]
    assigned_department = f"{graph}/{ids['department']}"
    move = {"action": "reparent", "parent_id": destination, "revision": 1}
    assert director.post(assigned_department + "/structure", json=move).status_code == 200
    assert director.post(assigned_department + "/structure", json=move).status_code == 409
    assert staff.get("/api/organization/chart").json()["items"] == [
        {"id": ids["department"], "name": "Operations"},
    ]
    after = [[(response.status_code, response.json()) for path in parity_paths
              if (response := account.get(path)) is not None] for account in actors]
    assert after == before
    with sessions() as db:
        revisions = db.scalars(select(DepartmentParentChange.revision).where(
            DepartmentParentChange.department_id == root["id"]).order_by(DepartmentParentChange.revision)).all()
        assert revisions == [1, 2]


def test_reciprocal_graph_writes_are_serialized(workspace):
    ids, sessions = workspace
    if sessions.kw["bind"].dialect.name != "postgresql":
        pytest.skip("Advisory locks require PostgreSQL")
    director = client("director")
    roots = [director.post("/api/departments", json={"name": name}).json()["id"]
             for name in ("East", "West")]

    def race(operation, keys):
        barrier = Barrier(2, timeout=10)

        def submit(index):
            with BrowserClient(app, cookies=director.cookies) as browser:
                barrier.wait()
                return operation(browser, keys[index], keys[1-index]).status_code

        with ThreadPoolExecutor(2) as pool:
            assert sorted(pool.map(submit, range(2))) == [200, 409]

    race(lambda browser, source, target: browser.post(f"/api/organization/departments/{source}/structure",
         json={"action": "reparent", "parent_id": target, "revision": 1}), roots)
    with sessions.begin() as db:
        actor = db.get(User, ids["director"])
        accounts = [User(company_id=actor.company_id, email=f"{name.lower().replace(' ', '-')}@example.com",
                         name=name, role="MANAGER", password="", department_id=ids["department"])
                    for name in ("Manager A", "Manager B")]
        db.add_all(accounts)
        db.flush()
        fields = {row.id: dict(name=row.name, email=row.email, department_id=row.department_id,
                              role=row.role, position="") for row in accounts}
    race(lambda browser, source, target: browser.patch(f"/api/employees/{source}",
         json={**fields[source], "manager_id": target}), list(fields))
