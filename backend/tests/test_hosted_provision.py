from datetime import date
from pathlib import Path
import runpy
import secrets
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (Company, Department, Event, LeaveEntitlement, LeaveReview, LeaveUsage,
                        Notification, Project, Request, SecurityEvent, Shift, Task, User)
from app.passwords import hasher
from app.policy import TenantContext, visible
from app.schemas import Login
from test_tenant_integrity import migrate, postgres_schema


tool = SimpleNamespace(**runpy.run_path(str(
    Path(__file__).resolve().parents[2] / "deploy/demo/provision_hosted.py"
)))


class MemoryVault:
    def __init__(self):
        self.entries = {}

    def get_credential(self, service, username):
        return self.entries.get(service)

    def get_password(self, service, username):
        return self.entries.get(service)

    def set_password(self, service, username, password):
        self.entries[service] = password

    def delete_password(self, service, username):
        del self.entries[service]


@pytest.mark.parametrize("confirmed", [False, True])
def test_operator_confirmation_and_sanitized_failure(monkeypatch, capsys, confirmed):
    host = "ep-demo.region.neon.tech"
    vault = MagicMock()
    vault.get_password.return_value = secrets.token_urlsafe(32)
    backend = MagicMock()
    backend.WinVaultKeyring.return_value = vault
    monkeypatch.setitem(sys.modules, "keyring.backends.Windows", backend)
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(sys, "argv", ["provision_hosted.py", "--host", host, "--database", "demo",
                                     "--provision-0008"])
    monkeypatch.setattr("builtins.input", lambda prompt: f"{host}/demo" if confirmed else "wrong")
    environment = {"PGHOSTADDR": "127.0.0.1"}
    monkeypatch.setitem(tool.main.__globals__, "os", SimpleNamespace(environ=environment))
    create = MagicMock(side_effect=RuntimeError("sensitive marker"))
    monkeypatch.setitem(tool.main.__globals__, "operator_engine", create)
    with pytest.raises(SystemExit) as error:
        tool.main()
    assert error.value.code == 1
    output = capsys.readouterr()
    assert not output.out and "sensitive marker" not in output.err
    assert vault.get_password.return_value not in output.err
    if confirmed:
        assert "PGHOSTADDR" not in environment
        vault.get_password.assert_called_once_with(tool.SERVICE, tool.ROLE)
        assert vault.persist == "local machine"
        url, mode = create.call_args.args
        assert (url.host, url.database, url.username, mode) == (host, "demo", tool.ROLE, "demo")
        assert url.query == {"sslmode": "verify-full", "channel_binding": "require"}
    else:
        backend.WinVaultKeyring.assert_not_called()
        create.assert_not_called()


def test_vault_conflict_preserves_existing_entry():
    vault = MemoryVault()
    existing = f"{tool.SERVICE}/accounts/local/db/second"
    vault.entries[existing] = "existing"
    with pytest.raises(tool.ProvisionError, match="conflict"):
        tool.save_credentials(vault, "local/db", {"first": "one", "second": "two"})
    assert vault.entries == {existing: "existing"}


@pytest.mark.parametrize("failure", ["tls", "role", "database", "schema", "version", "encoding",
                                     "lock", "revision", "multiple_heads", "populated"])
def test_preflight_rejects_unsafe_targets(failure):
    connection = MagicMock()
    connection.connection.driver_connection.pgconn.ssl_in_use = failure != "tls"
    actual = [tool.ROLE, tool.ROLE, "demo", "public", True, "UTF8", "UTF8"]
    for index, name in enumerate(["role", "session", "database", "schema", "version", "encoding"]):
        if name == failure:
            actual[index] = None
    connection.execute.return_value.one.return_value = tuple(actual)
    connection.scalar.side_effect = [failure != "lock", 1 if failure == "populated" else None, None]
    connection.scalars.return_value.all.return_value = {
        "revision": ["0007"], "multiple_heads": ["0008", "0009"]
    }.get(failure, ["0008"])
    with pytest.raises(tool.ProvisionError):
        tool.verify_target(connection, "demo")


def test_provision_rollback_and_isolation(postgres_schema, migrate, monkeypatch, capsys):
    engine, _ = postgres_schema
    migrate("upgrade", "0008")
    # The fixture owns a private schema, so exercise the transaction separately from public preflight.
    monkeypatch.setitem(tool.provision.__globals__, "verify_target", lambda connection, database: None)
    monkeypatch.setitem(tool.provision.__globals__, "today", lambda: date(2026, 12, 21))
    vault = MemoryVault()

    def fail_after_write(service, email, password):
        vault.entries[service] = password
        if len(vault.entries) == 3:
            raise RuntimeError("sensitive marker")

    with monkeypatch.context() as patch:
        patch.setattr(vault, "set_password", fail_after_write)
        with pytest.raises(tool.ProvisionError, match="credential storage") as error:
            tool.provision(engine, vault)
    assert "sensitive marker" not in str(error.value)
    assert not vault.entries
    with engine.connect() as connection:
        for model in (Company, User, Request, LeaveReview, Event, SecurityEvent):
            assert connection.scalar(select(func.count()).select_from(model)) == 0

    tool.provision(engine, vault)
    assert len(set(vault.entries.values())) == len(vault.entries) == 10
    with Session(engine) as db:
        companies = db.scalars(select(Company)).all()
        assert {row.name for row in companies} == {"Учебная компания «Север»", "Учебная компания «Юг»"}
        for company in companies:
            assert company.demo
            users = db.scalars(select(User).where(User.company_id == company.id)).all()
            assert sorted(user.role for user in users) == ["DIRECTOR", "EMPLOYEE", "HR", "HR", "MANAGER"]
            for user in users:
                password = next(value for key, value in vault.entries.items() if key.endswith("/" + user.email))
                assert len(password) >= 40 and hasher.verify(user.password, password)
                Login(email=user.email, password=password)
                assert set(db.scalars(select(LeaveEntitlement.year).where(
                    LeaveEntitlement.user_id == user.id, LeaveEntitlement.days == 24))) == {2026, 2027}
            director = next(user for user in users if user.role == "DIRECTOR")
            actor = TenantContext(director, "local-test")
            assert {user.id for user in db.scalars(visible(User, actor))} == {user.id for user in users}
            employee = next(user for user in users if user.role == "EMPLOYEE")
            assert db.get(User, employee.manager_id).role == "MANAGER"
            assert db.get(Department, employee.department_id).parent_id == director.department_id
            for model, count in ((Project, 2), (Task, 2), (Shift, 35), (Request, 4), (LeaveReview, 3),
                                 (Event, 17), (SecurityEvent, 10)):
                assert db.scalar(select(func.count()).select_from(model).where(model.company_id == company.id)) == count
            assert db.scalar(select(Notification.id).where(Notification.company_id == company.id))
            assert sorted(db.execute(select(LeaveUsage.year, LeaveUsage.days).where(
                LeaveUsage.company_id == company.id))) == [(2026, 1), (2027, 2)]
            for row in db.scalars(select(Request).where(Request.company_id == company.id)):
                review = db.scalar(select(LeaveReview).where(LeaveReview.request_id == row.id))
                if row.status == "PENDING":
                    assert review is None and row.revision == 1
                else:
                    assert review.outcome == row.status and review.revision == row.revision - 1
                    assert review.reviewer_id != row.user_id
    captured = capsys.readouterr()
    assert not captured.out and not captured.err
