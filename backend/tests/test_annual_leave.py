from concurrent.futures import ThreadPoolExecutor
from datetime import date
from statistics import median
from threading import Barrier
from time import perf_counter

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session

from app import annual_leave
from app.auth import cookie, issue
from app.config import database
from app.main import app
from app.models import Company, Event, LeaveEntitlement, LeaveReview, LeaveUsage, Notification, Request, User
from app.policy import TenantContext, read, scoped, visible
from test_tenant_integrity import HistoricalRequest, historical_user, migrate, postgres_schema


def test_leap_day_and_year_boundary():
    assert annual_leave.allocations(date(2023, 12, 31), date(2024, 2, 29)) == [(2023, 1), (2024, 60)]
    assert annual_leave.allocations(date(2024, 1, 1), date(2024, 12, 31)) == [(2024, 366)]


@pytest.mark.parametrize("baseline", ["0001", "0006"])
def test_legacy_usage_reconstruction(postgres_schema, migrate, baseline):
    engine, _ = postgres_schema
    migrate("upgrade", baseline)
    with Session(engine) as db, db.begin():
        company = Company(name="Legacy")
        db.add(company)
        db.flush()
        def account(name, role):
            fields = dict(company_id=company.id, name=name, role=role, email=f"{name}@example.invalid", password="")
            if baseline == "0001":
                return historical_user(db, **fields)
            user = User(**fields)
            db.add(user)
            db.flush()
            return user

        owner = account("applicant", "EMPLOYEE")
        invalid_owner = account("invalid", "EMPLOYEE")
        hr_id = account("reviewer", "HR").id
        cases = [
            ("2030-12-30", "2031-01-02", "APPROVED", None),
            ("2032-01-01", "2032-01-04", "APPROVED", "OVERLAP"),
            ("2032-01-02", "2032-01-02", "APPROVED", "OVERLAP"),
            ("2032-01-04", "2032-01-06", "APPROVED", "OVERLAP"),
            ("unverified", "2032-01-05", "APPROVED", "INVALID_DATES"),
            ("2033-01-01", "2033-01-02", "PENDING", None),
            ("2033-01-03", "2033-01-04", "RETURNED", None),
        ]
        for start, end, status, quarantine in cases:
            user_id = invalid_owner.id if quarantine == "INVALID_DATES" else owner.id
            db.add(HistoricalRequest(company_id=company.id, user_id=user_id, kind="LEAVE",
                                     subtype="ANNUAL", start=start, end=end, status=status))
        db.flush()
        original = list(db.execute(select(HistoricalRequest.id, HistoricalRequest.created_at,
                                          HistoricalRequest.updated_at).order_by(HistoricalRequest.id)))
        db.add(Event(company_id=company.id, actor_id=owner.id, entity="request",
                     entity_id=original[0].id, action="CREATED", detail={"synthetic": True}))
    migrate("upgrade", "head")
    migrate("check")
    with Session(engine) as db:
        rows = list(db.scalars(select(Request).order_by(Request.id)))
        assert [(r.start, r.end, r.status, r.leave_quarantine) for r in rows] == cases
        assert [(r.id, r.created_at, r.updated_at) for r in rows] == original
        assert [(r.year, r.days) for r in db.scalars(select(LeaveUsage).order_by(LeaveUsage.year))] == [(2030, 2), (2031, 2)]
        balances = list(db.scalars(select(LeaveEntitlement).order_by(LeaveEntitlement.year)))
        assert [(e.year, e.days, e.quarantined) for e in balances] == [
            (2030, None, False), (2031, None, False), (2032, None, True),
        ]
        assert db.scalar(select(LeaveReview)) is None
        actor = TenantContext(db.get(User, rows[0].user_id), "test")
        unresolved = annual_leave.balance(db, actor, actor.id, 2030)
        assert unresolved["remaining"] is None and unresolved["state"] == "UNRESOLVED"
        assert annual_leave.balance(db, actor, actor.id, 2032)["state"] == "QUARANTINED"
        assert annual_leave.balance(db, actor, rows[4].user_id, 2030)["state"] == "QUARANTINED"
        assert db.scalar(select(Event.detail)) == {"synthetic": True}
        reviewer = TenantContext(db.get(User, hr_id), "test")
        with pytest.raises(HTTPException, match="below recorded usage"):
            annual_leave.establish(db, reviewer, actor.id, 2030, 1, "Synthetic allowance")
        db.rollback()
        with pytest.raises(HTTPException, match="requires reconciliation"):
            annual_leave.establish(db, reviewer, actor.id, 2032, 7, "Synthetic allowance")
        db.rollback()
        result = annual_leave.establish(db, reviewer, actor.id, 2030, 7, "Synthetic allowance")
        assert result["remaining"] == 5
    assert "Leave downgrade blocked" in migrate("downgrade", "0006", succeeds=False).stderr


@pytest.fixture
def leave_db(postgres_schema, migrate):
    engine, _ = postgres_schema
    migrate("upgrade", "head")
    migrate("check")
    with Session(engine) as db, db.begin():
        company, other = Company(name="Tenant"), Company(name="Another tenant")
        db.add_all([company, other])
        db.flush()
        ids = {}
        for name, role, tenant in [("staff", "EMPLOYEE", company), ("hr", "HR", company),
                                   ("backup", "HR", company), ("manager", "MANAGER", company),
                                   ("outside", "HR", other), ("director", "DIRECTOR", company)]:
            user = User(company_id=tenant.id, name=name, email=f"{name}@example.invalid",
                        role=role, password="")
            db.add(user)
            db.flush()
            ids[name] = user.id
        for applicant in ("staff", "hr", "backup"):
            for year in (2030, 2031):
                db.add(LeaveEntitlement(company_id=company.id, user_id=ids[applicant], year=year, days=5))
    return engine, ids


def submit(db, applicant, start, end, **options):
    actor = TenantContext(db.get(User, applicant), "test")
    return annual_leave.submit(db, actor, date.fromisoformat(start), date.fromisoformat(end), "", **options)


def decide(db, reviewer, request, **options):
    actor = TenantContext(db.get(User, reviewer), "test")
    row = read(db, visible(Request, actor), Request, request)
    read(db, scoped(User, actor), User, row.user_id, lock=True)
    row = read(db, visible(Request, actor), Request, request, lock=True)
    options.setdefault("expected", 1)
    return annual_leave.decide(db, actor, row, options.pop("status", "APPROVED"), "Test reason", **options)


def race(engine, *jobs):
    barrier = Barrier(len(jobs), timeout=10)

    def run(job):
        with Session(engine) as db:
            barrier.wait()
            try:
                return job(db)
            except HTTPException as error:
                return error.status_code

    with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
        return list(pool.map(run, jobs))


def test_cross_year_and_concurrent_idempotent_review(leave_db):
    engine, ids = leave_db
    with Session(engine) as db:
        with pytest.raises(HTTPException, match="2032") as unavailable:
            submit(db, ids["staff"], "2031-12-31", "2032-01-01")
        assert unavailable.value.status_code == 409
        db.rollback()
        row = submit(db, ids["staff"], "2030-12-30", "2031-01-02", key="submit")
        assert submit(db, ids["staff"], "2030-12-30", "2031-01-02", key="submit") == row
        assert db.scalar(select(LeaveUsage)) is None
    result = race(engine, *[
        lambda db: decide(db, ids["hr"], row["id"], key="same", expected=1)
    ] * 2)
    assert result[0] == result[1]
    assert result[0]["status"] == "APPROVED"
    with Session(engine) as db:
        assert [(r.year, r.days) for r in db.scalars(select(LeaveUsage).order_by(LeaveUsage.year))] == [(2030, 2), (2031, 2)]
        assert len(list(db.scalars(select(LeaveReview)))) == 1
    with pytest.raises(DBAPIError, match="immutable"), engine.begin() as db:
        db.execute(text("UPDATE leave_reviews SET reason = 'rewritten'"))


def test_competing_requests_and_overlapping_submissions(leave_db):
    engine, ids = leave_db
    result = race(engine,
                  lambda db: submit(db, ids["staff"], "2030-01-01", "2030-01-04"),
                  lambda db: submit(db, ids["staff"], "2030-01-01", "2030-01-04"))
    assert result.count(409) == 1
    first = next(result for result in result if isinstance(result, dict))
    with Session(engine) as db:
        second = submit(db, ids["staff"], "2030-01-10", "2030-01-13")
    result = race(engine, lambda db: decide(db, ids["hr"], first["id"]),
                  lambda db: decide(db, ids["backup"], second["id"]))
    assert result.count(409) == 1
    with Session(engine) as db:
        assert db.scalar(select(LeaveUsage.days)) == 4


def test_concurrent_hr_submissions_can_notify_each_other(leave_db, monkeypatch):
    engine, ids = leave_db
    notification_barrier = Barrier(2, timeout=10)
    original = annual_leave.notify

    def notify(db, actor, recipient, message):
        if recipient != actor.id:
            notification_barrier.wait()
        original(db, actor, recipient, message)

    monkeypatch.setattr(annual_leave, "notify", notify)
    results = race(engine,
                   lambda db: submit(db, ids["hr"], "2030-01-01", "2030-01-01"),
                   lambda db: submit(db, ids["backup"], "2030-01-01", "2030-01-01"))
    assert all(row["status"] == "PENDING" for row in results)


def test_scopes_stale_revision_and_rollback(leave_db, monkeypatch):
    engine, ids = leave_db
    with Session(engine) as db:
        row = submit(db, ids["staff"], "2030-02-01", "2030-02-01")
    for account, expected in [("outside", 404), ("manager", 404), ("director", 404)]:
        with Session(engine) as db, pytest.raises(HTTPException) as denied:
            decide(db, ids[account], row["id"])
        assert denied.value.status_code == expected
    with Session(engine) as db:
        assert decide(db, ids["hr"], row["id"], status="RETURNED", expected=1)["revision"] == 2
        assert submit(db, ids["staff"], "2030-02-02", "2030-02-02", request_id=row["id"], expected=2)["revision"] == 3
    with Session(engine) as db, pytest.raises(HTTPException) as stale:
        decide(db, ids["hr"], row["id"], expected=1)
    assert stale.value.status_code == 409
    with Session(engine) as db:
        original_notes = len(list(db.scalars(select(Notification))))

    def invalid_notification(db, actor, recipient, message):
        db.add(Notification(company_id=actor.company_id, user_id=ids["outside"], message=message))

    monkeypatch.setattr(annual_leave, "notify", invalid_notification)
    with Session(engine) as db, pytest.raises(IntegrityError):
        decide(db, ids["hr"], row["id"], expected=3, key="rollback")
    with Session(engine) as db:
        assert db.get(Request, row["id"]).status == "PENDING"
        assert db.scalar(select(LeaveUsage)) is None
        assert len(list(db.scalars(select(LeaveReview)))) == 1
        assert len(list(db.scalars(select(Notification)))) == original_notes


def test_queue_query_plan_at_1000_employees(leave_db, capsys, monkeypatch):
    engine, ids = leave_db
    with engine.begin() as db:
        db.execute(text("""
            INSERT INTO users(company_id, email, password, name, role, position, phone, leave_days, created_at, updated_at)
            SELECT 1, 'load-' || i || '@example.invalid', '', 'Synthetic', 'EMPLOYEE', '', '', 24, now(), now()
            FROM generate_series(1, 1000) i
        """))
        db.execute(text("""
            INSERT INTO requests(company_id, user_id, kind, subtype, start, "end", comment, status, created_at, updated_at)
            SELECT company_id, users.id, 'LEAVE', 'ANNUAL', '2030-01-01', '2030-01-01', '',
                   CASE WHEN n = 1 THEN 'PENDING' ELSE 'REJECTED' END, now(), now()
            FROM users CROSS JOIN generate_series(1, 10) n WHERE email LIKE 'load-%'
        """))
        db.execute(text("ANALYZE requests"))
        query = """SELECT id, user_id, kind, subtype, start, "end", status, revision
                   FROM requests WHERE company_id = 1 AND kind = 'LEAVE'
                   AND subtype = 'ANNUAL' AND status = 'PENDING' AND user_id <> 2
                   AND id < :before ORDER BY id DESC LIMIT 26"""
        first = db.execute(text(query), {"before": 2147483647}).scalars().all()
        second = db.execute(text(query), {"before": first[24]}).scalars().all()
        assert len(first) == len(second) == 26
        assert set(first[:25]).isdisjoint(second[:25])
        plans = [db.execute(text("EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + query),
                            {"before": first[24]}).scalar()[0] for _ in range(20)]
        times = sorted(plan["Execution Time"] for plan in plans)
        assert times[18] < 50
        with capsys.disabled():
            index = plans[-1]["Plan"].get("Plans", [{}])[0].get("Index Name")
            print(f"Queue SQL, 1,000 employees / 10,000 requests: median {median(times):.3f} ms, "
                  f"p95 {times[18]:.3f} ms, index {index}.")

    with Session(engine) as db, db.begin():
        token = issue(db, db.get(User, ids["hr"]), 600, "login")

    def connection():
        with Session(engine) as db:
            yield db

    monkeypatch.setitem(app.dependency_overrides, database, connection)
    start = Barrier(9, timeout=15)
    written = Barrier(9, timeout=15)

    def reader():
        with TestClient(app, cookies={cookie: token}) as client:
            path = "/api/leave/review-queue"
            initial = client.get(path).json()
            start.wait()
            written.wait()
            next_page = client.get(path, params={"before": initial["next_cursor"]})
            assert [item["id"] for item in next_page.json()["items"]] == second[:25]
            samples = []
            for _ in range(40):
                before = perf_counter()
                response = client.get(path)
                samples.append(((perf_counter() - before) * 1000, response.status_code))
            return samples

    with ThreadPoolExecutor(max_workers=8) as pool:
        readers = [pool.submit(reader) for _ in range(8)]
        start.wait()
        with Session(engine) as db, db.begin():
            db.add(Request(company_id=1, user_id=ids["staff"], kind="LEAVE", subtype="ANNUAL",
                           start="2031-01-01", end="2031-01-01"))
        written.wait()
        samples = [sample for worker in readers for sample in worker.result()]
    elapsed = sorted(ms for ms, _ in samples)
    errors = sum(code != 200 for _, code in samples)
    with capsys.disabled():
        print(f"Queue ASGI API, 8 clients / {len(samples)} requests: median {median(elapsed):.2f} ms, "
              f"p95 {elapsed[303]:.2f} ms, p99 {elapsed[316]:.2f} ms, errors {errors}/{len(samples)}.")
    assert errors == 0
