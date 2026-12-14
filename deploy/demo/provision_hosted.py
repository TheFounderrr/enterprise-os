"""One-time Windows operator provisioning for a migrated, empty hosted demo."""

import argparse
from datetime import timedelta
import os
from pathlib import Path
import re
import secrets
import sys
from uuid import uuid4

from sqlalchemy import select, text
from sqlalchemy.engine import URL
from sqlalchemy.orm import Session

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

from app import annual_leave
from app.database_config import operator_engine
from app.models import Company, Department, LeaveSettings, Notification, Project, Request, Shift, Task, User
from app.passwords import hasher
from app.policy import TenantContext
from app.security_audit import request_id
from app.services import today


ROLE = "enterprise_migrator_limited"
SERVICE = "EnterpriseOS-Neon-Demo"
COMPANIES = {"north": "Учебная компания «Север»", "south": "Учебная компания «Юг»"}
ACCOUNTS = {
    "director": ("DIRECTOR", "Директор"),
    "hr1": ("HR", "Специалист по кадрам № 1"),
    "hr2": ("HR", "Специалист по кадрам № 2"),
    "manager": ("MANAGER", "Руководитель группы"),
    "employee": ("EMPLOYEE", "Инженер"),
}


class ProvisionError(Exception):
    """Only fixed, operator-safe messages belong here."""


def verify_target(connection, database):
    if not connection.connection.driver_connection.pgconn.ssl_in_use:
        raise ProvisionError("Client TLS verification failed.")
    actual = connection.execute(text("""
        SELECT current_user, session_user, current_database(), current_schema()::text,
               current_setting('server_version_num')::int BETWEEN 160000 AND 169999,
               current_setting('server_encoding'), current_setting('client_encoding')
    """)).one()
    if actual != (ROLE, ROLE, database, "public", True, "UTF8", "UTF8"):
        raise ProvisionError("Target, role, PostgreSQL version or encoding mismatch.")
    if not connection.scalar(text("SELECT pg_try_advisory_xact_lock(861629008)")):
        raise ProvisionError("Migration or provisioning is already running.")
    connection.execute(text("SET LOCAL search_path TO public"))
    connection.execute(text("SET LOCAL lock_timeout = '5s'"))
    if connection.scalars(text("SELECT version_num FROM public.alembic_version")).all() != ["0008"]:
        raise ProvisionError("Expected exactly revision 0008.")
    connection.execute(text("LOCK TABLE public.companies, public.users IN SHARE ROW EXCLUSIVE MODE"))
    if (connection.scalar(select(Company.id).limit(1)) is not None
            or connection.scalar(select(User.id).limit(1)) is not None):
        raise ProvisionError("Existing application data. Provisioning refused.")


def leave_scenarios(db, users, day):
    actors = {login: TenantContext(user, uuid4().hex) for login, user in users.items()}
    for login, user in users.items():
        reviewer = actors["hr2" if login == "hr1" else "hr1"]
        for year in (day.year, day.year + 1):
            annual_leave.establish(db, reviewer, user.id, year, 24, "Учебный годовой лимит")

    for login, offset, outcome, reason in (
        ("employee", 10, "APPROVED", ""),
        ("manager", 17, "RETURNED", "Уточните даты замещения"),
        ("hr1", 24, "PENDING", ""),
        ("employee", 31, "REJECTED", "Период совпадает с учебной проверкой"),
    ):
        start = day + timedelta(days=offset)
        submitted = annual_leave.submit(db, actors[login], start, start + timedelta(days=2),
                                        "Ежегодный отпуск", key=uuid4().hex)
        if outcome != "PENDING":
            row = db.get(Request, submitted["id"], with_for_update=True)
            annual_leave.decide(db, actors["hr2"], row, outcome, reason,
                                expected=submitted["revision"], key=uuid4().hex)


def create_company(db, slug, day, passwords):
    company = Company(name=COMPANIES[slug], demo=True)
    db.add(company)
    db.flush()
    db.add(LeaveSettings(company_id=company.id, timezone="Asia/Almaty"))
    leadership = Department(company_id=company.id, name="Управление")
    db.add(leadership)
    db.flush()
    team = Department(company_id=company.id, name="Проектная группа", parent_id=leadership.id)
    db.add(team)
    db.flush()
    users = {}
    for login, (role, position) in ACCOUNTS.items():
        email = f"{slug}.{login}@demo.example"
        password = secrets.token_urlsafe(32)
        passwords[email] = password
        manager = users.get("manager" if login == "employee" else "director")
        department = team if role in ("MANAGER", "EMPLOYEE") else leadership
        user = User(company_id=company.id, email=email, password=hasher.hash(password),
                    name=f"{position} · {company.name}", role=role, position=position,
                    department_id=department.id, manager_id=manager.id if manager else None)
        db.add(user)
        db.flush()
        users[login] = user
        db.add(Notification(company_id=company.id, user_id=user.id, message="Учебная запись готова"))
        for offset in range(7):
            shift_day = day + timedelta(days=offset)
            db.add(Shift(company_id=company.id, user_id=user.id, day=shift_day.isoformat(),
                         kind="DAY" if shift_day.weekday() < 5 else "OFF"))

    for index, (name, task) in enumerate((("Новый офис", "Проверить план помещений"),
                                         ("Учебный стенд", "Подготовить чертежи"))):
        project = Project(company_id=company.id, department_id=team.id, name=name,
                          description="Учебный проект", deadline=(day + timedelta(days=30 + index)).isoformat())
        db.add(project)
        db.flush()
        db.add(Task(company_id=company.id, project_id=project.id, user_id=users["employee"].id,
                    name=task, description="Задача проектной группы", priority="MEDIUM",
                    status="IN_PROGRESS" if index else "TODO", deadline=(day + timedelta(days=5 + index)).isoformat()))
    leave_scenarios(db, users, day)


def save_credentials(vault, target, passwords):
    # One Windows target per login avoids keyring's multi-user credential relocation.
    written = []
    try:
        for email, password in passwords.items():
            service = f"{SERVICE}/accounts/{target}/{email}"
            if vault.get_credential(service, None) or vault.get_password(service, email) is not None:
                raise ProvisionError("Credential conflict. Reconcile the local vault before retrying.")
            written.append((service, email))
            vault.set_password(service, email, password)
            if vault.get_password(service, email) != password:
                raise ProvisionError("Credential readback failed.")
    except BaseException:
        incomplete = False
        for service, email in reversed(written):
            try:
                value = vault.get_password(service, email)
                if value == passwords[email]:
                    vault.delete_password(service, email)
                elif value is not None:
                    incomplete = True
            except Exception:
                incomplete = True
        if incomplete:
            raise ProvisionError("Database rolled back. Check local vault cleanup privately.") from None
        raise


def provision(engine, vault):
    stage = "connection"
    passwords = {}
    try:
        with engine.begin() as connection:
            stage = "target verification"
            verify_target(connection, engine.url.database)
            stage = "synthetic data and workflow validation"
            # Workflow commits flush into this outer transaction. Only engine.begin commits it.
            with Session(connection, join_transaction_mode="rollback_only", expire_on_commit=False) as db:
                day = today()
                token = request_id.set(uuid4().hex)
                try:
                    for slug in COMPANIES:
                        create_company(db, slug, day, passwords)
                    db.flush()
                    if set(db.scalars(select(Company.name))) != set(COMPANIES.values()):
                        raise ProvisionError("UTF-8 company verification failed.")
                finally:
                    request_id.reset(token)
            stage = "credential storage"
            save_credentials(vault, f"{engine.url.host}/{engine.url.database}", passwords)
            # A lost commit acknowledgement can mean success. Never erase credentials here.
            stage = "commit (outcome uncertain, retain credentials and verify privately)"
    except ProvisionError:
        raise
    except (Exception, KeyboardInterrupt):
        raise ProvisionError(f"Provisioning failed during {stage}.") from None
    finally:
        passwords.clear()


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--host", required=True)
    parser.add_argument("--database", required=True)
    parser.add_argument("--provision-0008", action="store_true", required=True)
    args = parser.parse_args()
    if (sys.platform != "win32" or not re.fullmatch(
            r"ep-(?![a-z0-9-]*-pooler\.)[a-z0-9-]+(?:\.[a-z0-9-]+)+\.neon\.tech", args.host)
            or not re.fullmatch(r"[a-z][a-z0-9_]{0,62}", args.database)):
        parser.error("Use Windows and an approved direct Neon host and database.")
    try:
        target = f"{args.host}/{args.database}"
        if input(f"Type {target} to provision two synthetic companies at revision 0008: ") != target:
            raise ProvisionError("Target confirmation failed.")
        from keyring.backends.Windows import WinVaultKeyring

        vault = WinVaultKeyring()
        vault.persist = "local machine"
        password = vault.get_password(SERVICE, ROLE)
        if not password:
            raise ProvisionError("Migrator credential unavailable.")
        for name in list(os.environ):
            if name.upper().startswith("PG"):
                del os.environ[name]
        url = URL.create("postgresql+psycopg", ROLE, password, args.host, 5432, args.database,
                         {"sslmode": "verify-full", "channel_binding": "require"})
        provision(operator_engine(url, "demo"), vault)
    except ProvisionError as error:
        parser.exit(1, f"{error}\n")
    except (Exception, KeyboardInterrupt):
        parser.exit(1, "Operator confirmation, credential access or database configuration failed.\n")
    print("Synthetic companies provisioned. Credentials verified in Windows Credential Manager.")


if __name__ == "__main__":
    main()
