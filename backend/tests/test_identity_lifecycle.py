from concurrent.futures import ThreadPoolExecutor, TimeoutError
from threading import Barrier, Event

import pytest
from conftest import BrowserClient
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Company, Invitation, User
from app.policy import DIRECTOR, EMPLOYEE, HR
from test_authorization import authorization_workspace
from test_tenant_integrity import historical_user, migrate, postgres_schema


class Mailbox(list):
    def __repr__(self):
        return "<synthetic mailbox>"


@pytest.fixture
def identity(authorization_workspace, monkeypatch):
    from app import mail

    messages = Mailbox()

    def send(email, subject, purpose, token, minutes):
        messages.append((email, purpose, token))
        return True

    monkeypatch.setattr(mail, "send_link", send)
    monkeypatch.setattr(mail, "configured", lambda: True)
    return (*authorization_workspace, messages)


def login(client, email, password):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def employee_input(email, department, role=EMPLOYEE):
    return {"name": "Synthetic identity", "email": email, "department_id": department,
            "position": "Synthetic", "role": role}


def test_invitation_authorization_delivery_and_single_use(identity, postgres_schema):
    from app.identity import digest

    app, companies, password, _, messages = identity
    alpha, beta = companies["alpha"], companies["beta"]
    email = "invitee@example.com"
    fields = employee_input(email, alpha["department"])
    with BrowserClient(app) as admin, BrowserClient(app) as invitee, BrowserClient(app) as foreign:
        assert login(admin, alpha["accounts"][HR]["user"].email, password).status_code == 200
        assert login(foreign, beta["accounts"][DIRECTOR]["user"].email, password).status_code == 200
        assert admin.post("/api/employees", json={**fields, "role": HR}).status_code == 403
        response = admin.post("/api/employees", json={**fields, "password": password})
        assert response.status_code == 201
        employee_id = response.json()["id"]
        assert response.json()["status"] == "INVITED" and response.json()["invitation_sent"]
        token = messages[-1][2]
        assert messages[-1][:2] == (email, "invite") and token not in response.text
        engine, _ = postgres_schema
        with Session(engine) as db:
            row = db.get(Invitation, employee_id)
            assert (row.email, row.company_id, row.token_hash) == (
                email, alpha["accounts"][HR]["user"].company_id, digest(token),
            )
            assert db.get(User, employee_id).password == ""
        assert login(invitee, email, password).status_code == 401
        path = f"/api/employees/{employee_id}/invitation"
        accept = "/api/auth/invitations/accept"
        assert foreign.post(path).status_code == 404
        assert foreign.delete(path).status_code == 404
        assert foreign.post(f"/api/employees/{employee_id}/deactivate").status_code == 404
        assert admin.delete(path).status_code == 200
        assert invitee.post(accept, json={"token": token, "password": password}).status_code == 400
        assert admin.post(path).status_code == 200
        expired = messages[-1][2]
        with Session(engine) as db, db.begin():
            db.execute(update(Invitation).where(Invitation.user_id == employee_id).values(expires=0))
        assert invitee.post(accept, json={"token": expired, "password": password}).status_code == 400
        assert admin.post(path).status_code == 200
        replaced = messages[-1][2]
        new_email = "updated.invitee@example.com"
        assert admin.patch(f"/api/employees/{employee_id}", json={**fields, "email": new_email}).status_code == 200
        assert invitee.post(accept, json={"token": replaced, "password": password}).status_code == 400
        assert admin.post(path).status_code == 200
        assert messages[-1][:2] == (new_email, "invite")
        payload = {"token": messages[-1][2], "password": password}
        invalid = invitee.post(accept, json={"token": "bad-token", "password": "short-pw"})
        assert invalid.status_code == 422 and "short-pw" not in invalid.text and "bad-token" not in invalid.text
        barrier = Barrier(2)

        def accept_concurrently():
            with BrowserClient(app) as client:
                barrier.wait(timeout=10)
                return client.post(accept, json=payload).status_code

        with ThreadPoolExecutor(2) as pool:
            calls = [pool.submit(accept_concurrently) for _ in range(2)]
            assert sorted(call.result(timeout=15) for call in calls) == [200, 400]
        assert login(invitee, new_email, password).status_code == 200
        assert invitee.get("/api/me").json()["status"] == "ACTIVE"
        assert admin.post(path).status_code == 409


def test_revocation_on_password_role_email_and_deactivation(identity):
    app, companies, password, _, messages = identity
    alpha = companies["alpha"]
    director = alpha["accounts"][DIRECTOR]["user"]
    employee = alpha["accounts"][EMPLOYEE]["user"]
    path = f"/api/employees/{employee.id}"
    with BrowserClient(app) as admin, BrowserClient(app) as staff, BrowserClient(app) as other_session:
        assert login(admin, director.email, password).status_code == 200
        assert login(staff, employee.email, password).status_code == 200
        assert login(other_session, employee.email, password).status_code == 200
        assert staff.post(path + "/deactivate").status_code == 403
        assert admin.post(f"/api/employees/{director.id}/deactivate").status_code == 403
        assert staff.post("/api/auth/recover", json={"email": employee.email}).status_code == 200
        reset_token = messages[-1][2]
        new_password = password + "-new"
        assert staff.post("/api/auth/password", json={
            "current_password": password, "password": new_password,
        }).status_code == 200
        assert staff.get("/api/me").status_code == 401
        assert other_session.get("/api/me").status_code == 401
        assert staff.post("/api/auth/reset", json={"token": reset_token, "password": password}).status_code == 400
        assert login(staff, employee.email, password).status_code == 401

        assert login(staff, employee.email, new_password).status_code == 200
        fields = employee_input(employee.email, alpha["department"], "MANAGER")
        assert admin.patch(path, json=fields).status_code == 200
        assert staff.get("/api/me").status_code == 401
        assert login(staff, employee.email, new_password).status_code == 200
        fields["email"] = "moved.identity@example.com"
        assert admin.patch(path, json=fields).status_code == 200
        assert staff.get("/api/me").status_code == 401
        assert login(staff, fields["email"], new_password).status_code == 200
        assert staff.post("/api/auth/recover", json={"email": fields["email"]}).status_code == 200
        reset_token = messages[-1][2]
        assert admin.post(path + "/deactivate").json()["status"] == "DEACTIVATED"
        assert admin.post(path + "/deactivate").status_code == 200
        assert staff.get("/api/me").status_code == 401
        assert login(staff, fields["email"], new_password).status_code == 401
        assert staff.post("/api/auth/reset", json={"token": reset_token, "password": password}).status_code == 400
        assert admin.get(path + "/edit").json()["status"] == "DEACTIVATED"


def test_concurrent_login_cannot_survive_deactivation(identity, monkeypatch):
    from app import auth

    app, companies, password, _, _ = identity
    accounts = companies["alpha"]["accounts"]
    employee = accounts[EMPLOYEE]["user"]
    original = auth.locked_account
    held, release, started = Event(), Event(), Event()

    def pause_login(db, *filters):
        user = original(db, *filters)
        if user and user.id == employee.id:
            held.set()
            assert release.wait(timeout=10)
        return user

    monkeypatch.setattr(auth, "locked_account", pause_login)
    with BrowserClient(app) as admin, BrowserClient(app) as staff, ThreadPoolExecutor(2) as pool:
        assert login(admin, accounts[DIRECTOR]["user"].email, password).status_code == 200

        def deactivate():
            started.set()
            return admin.post(f"/api/employees/{employee.id}/deactivate")

        pending_login = pool.submit(login, staff, employee.email, password)
        try:
            assert held.wait(timeout=10)
            pending_deactivation = pool.submit(deactivate)
            assert started.wait(timeout=10)
            with pytest.raises(TimeoutError):
                pending_deactivation.result(timeout=0.2)
        finally:
            release.set()
        assert pending_login.result(timeout=15).status_code == 200
        assert pending_deactivation.result(timeout=15).status_code == 200
        assert staff.get("/api/me").status_code == 401


def test_director_role_and_activation_are_preserved_under_concurrent_updates(identity, postgres_schema):
    app, companies, password, _, _ = identity
    alpha = companies["alpha"]
    director = alpha["accounts"][DIRECTOR]["user"]
    hr = alpha["accounts"][HR]["user"]
    path = f"/api/employees/{director.id}"
    barrier = Barrier(2)

    def update_director(method, url, **kwargs):
        with BrowserClient(app) as client:
            assert login(client, hr.email, password).status_code == 200
            barrier.wait(timeout=10)
            return client.request(method, url, **kwargs).status_code

    with ThreadPoolExecutor(2) as pool:
        demote = pool.submit(update_director, "PATCH", path,
                             json=employee_input(director.email, alpha["department"]))
        deactivate = pool.submit(update_director, "POST", path + "/deactivate")
        assert [demote.result(timeout=15), deactivate.result(timeout=15)] == [403, 403]
    with Session(postgres_schema[0]) as db:
        account = db.get(User, director.id)
        assert (account.role, account.status) == (DIRECTOR, "ACTIVE")


def test_provisioning_creates_company_and_rolls_back_on_collision(identity, postgres_schema):
    from app.provision import ProvisionInput, provision_company

    app, companies, password, _, _ = identity
    engine, _ = postgres_schema
    existing_email = companies["alpha"]["accounts"][DIRECTOR]["user"].email
    with pytest.raises(IntegrityError), Session(engine) as db, db.begin():
        provision_company(db, ProvisionInput(company="Rejected Company", director="Synthetic", email=existing_email))
    email = "new.director@example.com"
    with Session(engine) as db, db.begin():
        assert db.scalar(select(Company).where(Company.name == "Rejected Company")) is None
        token = provision_company(db, ProvisionInput(company="New Company", director="Synthetic", email=email))
        director = db.scalar(select(User).where(User.email == email))
        assert (director.role, director.status) == (DIRECTOR, "INVITED")
    with BrowserClient(app) as client:
        assert login(client, email, password).status_code == 401
        assert client.post("/api/auth/invitations/accept", json={"token": token, "password": password}).status_code == 200
        assert login(client, email, password).status_code == 200
        profile = client.get("/api/me").json()
        assert profile["role"] == DIRECTOR and profile["company"] == "New Company"


def test_0005_backfill_and_safe_downgrade(postgres_schema, migrate):
    engine, _ = postgres_schema
    migrate("upgrade", "0004")
    with Session(engine) as db, db.begin():
        company = Company(name="Historical tenant")
        db.add(company)
        db.flush()
        employee = historical_user(db, company_id=company.id, name="Historical user",
                                   email="historical@example.com", role=EMPLOYEE, password="historical-hash")
    migrate("upgrade", "0005")
    with Session(engine) as db, db.begin():
        user = db.get(User, employee.id)
        assert (user.status, user.password) == ("ACTIVE", "historical-hash")
        user.status = "DEACTIVATED"
    blocked = migrate("downgrade", "0004", succeeds=False)
    assert "Identity downgrade blocked" in blocked.stderr
    assert "0005" in migrate("current").stdout
    with Session(engine) as db, db.begin():
        user = db.get(User, employee.id)
        assert user.status == "DEACTIVATED"
        user.status = "ACTIVE"
    migrate("downgrade", "0004")
    migrate("upgrade", "head")
    migrate("check")
