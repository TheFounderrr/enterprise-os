from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from time import perf_counter

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.models import Company, Department, DepartmentParentChange, User
from app.auth import cookie, issue
from app.config import database
from app.main import app
from app.policy import TenantContext
from app.organization import children, directory as search_directory
from app.organization_preflight import inspect_legacy
from test_tenant_integrity import HistoricalDepartment, migrate, postgres_schema


@pytest.mark.parametrize("deep", [False, True], ids=["flat", "deep"])
def test_organization_read_performance(postgres_schema, migrate, deep, monkeypatch):
    engine, _ = postgres_schema
    migrate("upgrade", "head")
    with Session(engine) as db, db.begin():
        company = Company(name="Synthetic organization")
        db.add(company)
        db.flush()
        actor = User(company_id=company.id, name="Director", role="DIRECTOR",
                     email="load-director@example.invalid", password="")
        db.add(actor)
        db.flush()
        actor_id, company_id = actor.id, company.id
        parent = None
        keys = []
        for index in range(64):
            dept = Department(company_id=company.id, name=f"Unit {index}", parent_id=parent)
            db.add(dept)
            db.flush()
            keys.append(dept.id)
            if deep:
                parent = dept.id
        db.execute(text("""
            INSERT INTO users(company_id, email, password, name, role, department_id, position,
                              phone, leave_days, created_at, updated_at)
            SELECT :company, 'person-' || n || '@example.invalid', '', 'Person ' || n,
                   'EMPLOYEE', (:first + (n % 64)), 'Synthetic title', '', 0, now(), now()
            FROM generate_series(1, 1000) n
        """), {"company": company_id, "first": keys[0]})
        db.execute(text("ANALYZE users"))
        db.execute(text("ANALYZE departments"))
    with Session(engine) as db:
        actor = TenantContext(db.get(User, actor_id), "fixture")
        original = search_directory(db, actor, "Person", None, None, 24)
        cursor = original["next_cursor"]
        baseline = search_directory(db, actor, "Person", None, cursor, 24)
        with Session(engine) as writer, writer.begin():
            writer.add(User(company_id=company_id, name="Person additional", role="EMPLOYEE",
                            email="additional@example.invalid", password="", department_id=keys[-1]))
        assert search_directory(db, actor, "Person", None, cursor, 24) == baseline
        sql = {
            "chart": ("SELECT id FROM departments WHERE company_id=:company AND archived_at IS NULL "
                      + ("AND parent_id=:parent " if deep else "AND parent_id IS NULL ") + "ORDER BY id LIMIT 26"),
            "directory": ("SELECT * FROM users WHERE company_id=:company AND id>:cursor "
                          "AND (name ILIKE '%person%' OR position ILIKE '%person%') ORDER BY id LIMIT 25"),
        }
        for label, read_page in (
            ("chart", lambda: children(db, actor, keys[-2] if deep else None, None, 25, False)),
            ("directory", lambda: search_directory(db, actor, "Person", None, cursor, 24)),
        ):
            elapsed = []
            for _ in range(100):
                start = perf_counter()
                result = read_page()
                elapsed.append((perf_counter() - start) * 1000)
                expected = (1 if deep else 25) if label == "chart" else 24
                assert len(result["items"]) == expected
            elapsed.sort()
            plan = db.execute(text("EXPLAIN (ANALYZE, FORMAT JSON) " + sql[label]),
                              {"company": company_id, "parent": keys[-2], "cursor": cursor}).scalar()[0]["Plan"]
            nodes = []
            while True:
                nodes.append(plan["Node Type"] + (" " + plan["Index Name"] if "Index Name" in plan else ""))
                if not plan.get("Plans"):
                    break
                plan = plan["Plans"][0]
            print(f"{'deep' if deep else 'flat'} {label}: p50={elapsed[49]:.2f}, "
                  f"p95={elapsed[94]:.2f}, p99={elapsed[98]:.2f} ms; 0/100 errors; "
                  f"{' -> '.join(nodes)}")

    with Session(engine) as db, db.begin():
        token = issue(db, db.get(User, actor_id), 600, "login")

    def connection():
        with Session(engine) as db:
            yield db

    monkeypatch.setitem(app.dependency_overrides, database, connection)
    chart = "/api/organization/chart" + (f"?parent_id={keys[-2]}" if deep else "")
    directory = f"/api/directory?q=Person&department_id={keys[-1]}&limit=5"

    first_pages_read = Barrier(9, timeout=20)
    insertion_committed = Barrier(9, timeout=20)

    def measure(path):
        with TestClient(app, cookies={cookie: token}) as client:
            if path == directory:
                response = client.get(path)
                assert response.status_code == 200
                first = response.json()
                cursor = first["next_cursor"]
                assert cursor is not None
                expected = client.get(path, params={"after": cursor}).json()
                first_pages_read.wait()
                insertion_committed.wait()
                assert client.get(path, params={"after": cursor}).json() == expected
            samples = []
            for _ in range(20):
                start = perf_counter()
                response = client.get(path)
                samples.append(((perf_counter() - start) * 1000, response.status_code))
            return samples

    for label, path in (("chart", chart), ("directory", directory)):
        with ThreadPoolExecutor(max_workers=8) as pool:
            readers = [pool.submit(measure, path) for _ in range(8)]
            if path == directory:
                first_pages_read.wait()
                with Session(engine) as db, db.begin():
                    db.add(User(company_id=company_id, name="Person concurrent", role="EMPLOYEE",
                                email="concurrent@example.invalid", password="", department_id=keys[-1]))
                insertion_committed.wait()
            results = [sample for reader in readers for sample in reader.result()]
        elapsed = sorted(ms for ms, _ in results)
        errors = sum(status != 200 for _, status in results)
        print(f"{'deep' if deep else 'flat'} authenticated ASGI {label}: clients=8 requests=160 "
              f"p50={elapsed[79]:.2f} p95={elapsed[151]:.2f} p99={elapsed[158]:.2f} ms errors={errors}")
        assert errors == 0


def test_legacy_organization_upgrade(postgres_schema, migrate):
    engine, _ = postgres_schema
    migrate("upgrade", "0007")
    with Session(engine) as db, db.begin():
        company = Company(name="Legacy organization")
        db.add(company)
        db.flush()
        original = HistoricalDepartment(company_id=company.id, name="Finance")
        db.add(original)
        db.flush()
        key = original.id
        db.add(HistoricalDepartment(company_id=company.id, name=" FINANCE "))
        first = User(company_id=company.id, email="legacy-first@example.invalid", name="First",
                     password="", role="MANAGER", status="DEACTIVATED", department_id=key)
        second = User(company_id=company.id, email="legacy-second@example.invalid", name="Second",
                      password="", role="MANAGER", department_id=key)
        db.add_all([first, second])
        db.flush()
        first.manager_id, second.manager_id = second.id, first.id
    with engine.begin() as db:
        db.exec_driver_sql("SET TRANSACTION READ ONLY")
        findings = inspect_legacy(db)
        assert findings["duplicate_root_name_groups"] == 1
        assert findings["accounts_in_manager_cycles"] == 2
        assert findings["inactive_manager_references"] == 1
        assert findings["blank_legacy_titles"] == 2
    assert "Organization preflight failed" in migrate("upgrade", "head", succeeds=False).stderr
    assert "0007" in migrate("current").stdout
    with engine.begin() as db:
        # Rename the synthetic collision to verify a clean retry.
        db.execute(text("UPDATE departments SET name = 'Payroll' WHERE id <> :key"), {"key": key})
    migrate("upgrade", "head")
    migrate("check")
    with Session(engine) as db:
        row = db.get(Department, key)
        assert (row.name, row.parent_id, row.legacy_observed) == ("Finance", None, True)
        assert db.scalar(select(DepartmentParentChange)) is None
        assert inspect_legacy(db)["accounts_in_manager_cycles"] == 2
    migrate("downgrade", "0007")
    migrate("upgrade", "head")
    with Session(engine) as db, db.begin():
        db.get(Department, key).revision = 2
    assert "Organization downgrade blocked" in migrate("downgrade", "0007", succeeds=False).stderr
    assert "0008" in migrate("current").stdout
