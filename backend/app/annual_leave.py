"""Annual leave accounting and approval transactions."""
import hashlib
import json
import re
from datetime import date
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError

from .models import LeaveCommand, LeaveEntitlement, LeaveReview, LeaveSettings, LeaveUsage, Request, User, now
from .policy import HR, audit, authorize, notify, read, scoped, visible
from .security_audit import Action, record_event, request_id as audit_request_id
from .services import record


def annual(kind, subtype):
    return kind == "LEAVE" and subtype == "ANNUAL"


def request_row(row):
    return record(row, "user_id", "kind", "subtype", "start", "end", "status", "revision")


def current_year(db, actor):
    settings = db.get(LeaveSettings, actor.company_id)
    try:
        zone = ZoneInfo(settings.timezone if settings else "Asia/Almaty")
    except (ValueError, ZoneInfoNotFoundError):
        return None
    return now().astimezone(zone).year


def allocations(start, end):
    if not 0 <= (end - start).days <= 365:
        raise HTTPException(422, "Invalid leave date range")
    return [
        (year, (min(end, date(year, 12, 31)) - max(start, date(year, 1, 1))).days + 1)
        for year in range(start.year, end.year + 1)
    ]


def invalid_legacy_dates(db, actor, applicant_id):
    return db.scalar(scoped(Request, actor).with_only_columns(Request.id).where(
        Request.user_id == applicant_id, Request.leave_quarantine == "INVALID_DATES",
    ).limit(1)) is not None


def balance(db, actor, applicant_id, year, *, lock=False, invalid_dates=None):
    query = select(LeaveEntitlement).where(
        LeaveEntitlement.company_id == actor.company_id, LeaveEntitlement.user_id == applicant_id,
        LeaveEntitlement.year == year,
    )
    row = db.scalar(query.with_for_update() if lock else query)
    used = db.scalar(select(func.coalesce(func.sum(LeaveUsage.days), 0)).where(
        LeaveUsage.company_id == actor.company_id, LeaveUsage.user_id == applicant_id, LeaveUsage.year == year,
    ))
    invalid = invalid_legacy_dates(db, actor, applicant_id) if invalid_dates is None else invalid_dates
    state = ("QUARANTINED" if invalid or (row and row.quarantined)
             else "ESTABLISHED" if row and row.days is not None else "UNRESOLVED")
    return {"year": year, "state": state, "entitlement": row.days if row else None,
            "recorded_usage": used, "remaining": row.days - used if state == "ESTABLISHED" else None}


def preview(db, actor, applicant_id, start, end, *, lock=False):
    periods = allocations(start, end)
    invalid = invalid_legacy_dates(db, actor, applicant_id)
    return [{**balance(db, actor, applicant_id, year, lock=lock, invalid_dates=invalid), "requested_days": days}
            for year, days in periods]


def validate_balance(periods):
    for period in periods:
        if period["state"] != "ESTABLISHED":
            raise HTTPException(409, f'Leave entitlement unavailable for {period["year"]}')
        if period["requested_days"] > period["remaining"]:
            raise HTTPException(409, f'Insufficient leave entitlement for {period["year"]}')


def overlapping(db, actor, applicant_id, start, end):
    query = scoped(Request, actor).where(
        Request.user_id == applicant_id, Request.status.in_(["PENDING", "APPROVED"]),
        Request.start <= end.isoformat(), Request.end >= start.isoformat(),
    )
    if db.scalar(query.limit(1)):
        raise HTTPException(409, "An active request already covers these dates")


def check_approved_overlap(db, actor, row):
    query = scoped(Request, actor).where(
        Request.user_id == row.user_id, Request.id != row.id, Request.status == "APPROVED",
        Request.start <= row.end, Request.end >= row.start,
    )
    if not annual(row.kind, row.subtype):
        query = query.where(Request.kind == "LEAVE", Request.subtype == "ANNUAL")
    if db.scalar(query.limit(1)):
        raise HTTPException(409, "An approved request already covers these dates")


def verify_revision(row, expected, *, required=False):
    if required and expected is None:
        raise HTTPException(409, "Request revision is required. Refresh and try again.")
    if expected is not None and row.revision != expected:
        raise HTTPException(409, "Request changed. Refresh and try again.")


def command(db, actor, operation, key, payload):
    if key is None:
        return None
    if not re.fullmatch(r"[a-zA-Z0-9._:-]{1,100}", key):
        raise HTTPException(422, "Invalid Idempotency-Key")
    fingerprint = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    existing = db.get(LeaveCommand, (actor.company_id, actor.id, operation, key))
    if existing:
        if existing.fingerprint != fingerprint:
            raise HTTPException(409, "Idempotency key was already used for another command")
        read(db, visible(Request, actor), Request, existing.request_id)
        return existing
    return LeaveCommand(company_id=actor.company_id, actor_id=actor.id, operation=operation,
                        key=key, fingerprint=fingerprint)


def finish(db, row, entry):
    result = request_row(row)
    if entry is not None:
        entry.request_id = row.id
        entry.response = result
        db.add(entry)
    db.commit()
    return result


def active_actor(db, actor, *, lock=False):
    query = scoped(User, actor).where(User.id == actor.id).execution_options(populate_existing=True)
    try:
        active = db.scalar(query.with_for_update(read=True, nowait=True) if lock else query)
    except OperationalError as error:
        if getattr(error.orig, "sqlstate", None) == "55P03":
            raise HTTPException(409, "Account authorization is being updated. Try again.") from None
        raise
    if active is None or active.status != "ACTIVE" or active.role != actor.role:
        raise HTTPException(403, "Account authorization changed")


def reviewers(actor, applicant_id):
    return scoped(User, actor).where(User.role == HR, User.status == "ACTIVE", User.id != applicant_id)


def has_reviewer(db, actor, applicant_id):
    return db.scalar(reviewers(actor, applicant_id).with_only_columns(User.id).limit(1)) is not None


def submit(db, actor, start, end, comment, *, request_id=None, expected=None, key=None):
    authorize(actor, "requests.resubmit" if request_id else "requests.submit")
    read(db, scoped(User, actor), User, actor.id, lock=True, no_key_update=True)
    active_actor(db, actor)
    row = None
    if request_id is not None:
        row = read(db, visible(Request, actor).where(Request.user_id == actor.id), Request, request_id, lock=True)
        if not annual(row.kind, row.subtype):
            raise HTTPException(409, "Request type cannot change")
    entry = command(db, actor, "resubmit" if request_id else "submit", key,
                    [request_id, expected, start.isoformat(), end.isoformat(), comment])
    if entry is not None and entry.response is not None:
        return entry.response
    if row is not None:
        verify_revision(row, expected, required=True)
        if row.status != "RETURNED":
            raise HTTPException(409, "Only returned requests can be resubmitted")
    validate_balance(preview(db, actor, actor.id, start, end, lock=True))
    overlapping(db, actor, actor.id, start, end)
    if row is None:
        row = Request(company_id=actor.company_id, user_id=actor.id, kind="LEAVE", revision=1)
        db.add(row)
        event = "CREATED"
    else:
        row.revision += 1
        event = "RESUBMITTED"
    row.subtype, row.status = "ANNUAL", "PENDING"
    row.start, row.end, row.comment = start.isoformat(), end.isoformat(), comment
    db.flush()
    audit(db, actor, "request", row.id, event)
    for reviewer in db.scalars(reviewers(actor, actor.id)):
        notify(db, actor, reviewer.id, "Новое заявление на рассмотрение")
    notify(db, actor, actor.id, "Заявление отправлено")
    return finish(db, row, entry)


def decide(db, actor, row, status, reason, *, expected=None, key=None):
    authorize(actor, "requests.decide")
    if row.user_id == actor.id:
        raise HTTPException(403, "Another authorized HR reviewer is required")
    active_actor(db, actor, lock=True)
    entry = command(db, actor, "decision", key, [row.id, expected, status, reason])
    if entry is not None and entry.response is not None:
        return entry.response
    verify_revision(row, expected, required=True)
    if row.status != "PENDING":
        raise HTTPException(409, "Request is no longer pending")
    if status != "APPROVED" and not reason.strip():
        raise HTTPException(422, "A decision reason is required")
    if status == "APPROVED":
        try:
            start, end = date.fromisoformat(row.start), date.fromisoformat(row.end)
            if start.isoformat() != row.start or end.isoformat() != row.end:
                raise ValueError()
        except (ValueError, TypeError):
            raise HTTPException(409, "Request dates require correction") from None
        periods = preview(db, actor, row.user_id, start, end, lock=True)
        validate_balance(periods)
        # Reject overlap with another approved absence. Other pending requests
        # are checked when each receives its own approval.
        check_approved_overlap(db, actor, row)
        for period in periods:
            db.add(LeaveUsage(company_id=actor.company_id, request_id=row.id, user_id=row.user_id,
                              year=period["year"], days=period["requested_days"]))
    db.add(LeaveReview(company_id=actor.company_id, request_id=row.id, reviewer_id=actor.id,
                       revision=row.revision, start=row.start, end=row.end, outcome=status, reason=reason))
    row.revision += 1
    row.status = status
    audit(db, actor, "request", row.id, status)
    notify(db, actor, row.user_id, {"APPROVED": "Заявление одобрено", "REJECTED": "Заявление отклонено",
                                  "RETURNED": "Заявление возвращено на исправление"}[status])
    return finish(db, row, entry)


def reviews(db, actor, row):
    return [record(review, "reviewer_id", "revision", "start", "end", "outcome", "reason", "created_at")
            for review in db.scalars(scoped(LeaveReview, actor).where(
                LeaveReview.request_id == row.id).order_by(LeaveReview.revision))]


def establish(db, actor, applicant_id, year, days, reason):
    authorize(actor, "leave.entitlements.establish")
    applicant = read(db, scoped(User, actor), User, applicant_id, lock=True, no_key_update=True)
    if actor.id == applicant.id:
        raise HTTPException(403, "Another authorized HR specialist must establish this entitlement")
    active_actor(db, actor, lock=True)
    if applicant.status not in ("INVITED", "ACTIVE"):
        raise HTTPException(409, "Account is not eligible for an entitlement")
    state = balance(db, actor, applicant.id, year, lock=True)
    if state["state"] != "UNRESOLVED":
        raise HTTPException(409, "Entitlement already established or requires reconciliation")
    if days < state["recorded_usage"]:
        raise HTTPException(409, "Entitlement cannot be below recorded usage")
    row = db.get(LeaveEntitlement, (actor.company_id, applicant.id, year))
    if row is None:
        row = LeaveEntitlement(company_id=actor.company_id, user_id=applicant.id, year=year)
        db.add(row)
    row.days = days
    audit(db, actor, "leave_entitlement", applicant.id, "ENTITLEMENT_ESTABLISHED", year=year,
          previous_days=None, days=days, reason=reason, request_id=audit_request_id.get())
    record_event(db, Action.LEAVE_ENTITLEMENT_ESTABLISHED, actor, target_id=applicant.id)
    db.commit()
    return {**state, "state": "ESTABLISHED", "entitlement": days, "remaining": days - state["recorded_usage"]}
