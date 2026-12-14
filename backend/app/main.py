from datetime import date, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, FastAPI, File, Form, Header, HTTPException, Path, Query, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from . import annual_leave, auth, documents, health, organization, schemas as s
from .config import database, security
from .http_security import HttpSecurity
from .identity import cancel_invitation, deliver_invitation, issue_invitation, revoke_identity_tokens
from .models import Company, Department, Document, DocumentContent, Event, Notification, Project, Request, SecurityEvent, Shift, Task, User
from .policy import DIRECTOR, EMPLOYEE, HR, MANAGER, TenantContext, audit, employee_target, notify, people, read, scoped, visible
from .security_audit import Action, Outcome, record_event
from .services import absence, dashboard, employee, history, project_info, projects_with_stats, record, staff_status, task, today

app = FastAPI(
    title="Enterprise OS Professional Edition", version="0.5.0-preview.1", debug=False,
    docs_url=None if security.production else "/docs",
    swagger_ui_oauth2_redirect_url=None,
    redoc_url=None if security.production else "/redoc",
    openapi_url=None if security.production else "/openapi.json",
)
app.add_middleware(HttpSecurity, settings=security)
api = APIRouter()
DB = Annotated[Session, Depends(database)]
Actor = Annotated[TenantContext, Depends(auth.current)]
CommandKey = Annotated[str | None, Header(alias="Idempotency-Key", max_length=100)]
RequestRevision = Annotated[int | None, Header(alias="X-Request-Revision", ge=1, le=2147483647)]
Cursor = Annotated[int | None, Query(ge=1, le=2147483647)]
PageSize = Annotated[int, Query(ge=1, le=100)]
ObjectId = Annotated[int, Path(ge=1, le=2147483647)]


@app.exception_handler(IntegrityError)
def conflict(request, error):
    return JSONResponse({"detail": "Такая запись уже существует или изменена другим пользователем"},
                        status_code=409)


@app.exception_handler(RequestValidationError)
def invalid_request(request, error):
    details = [{"loc": item["loc"], "type": item["type"], "msg": "Некорректное значение"}
               for item in error.errors()]
    return JSONResponse({"detail": details}, status_code=422)


def insert(db, user, model, entity, fields):
    item = model(company_id=user.company_id, **fields)
    db.add(item)
    db.flush()
    audit(db, user, entity, item.id, "CREATED")
    return item


@api.get("/me", dependencies=[auth.guard("profile.read")])
def me(db: DB, user: Actor):
    company = db.get(Company, user.company_id)
    account = user.account
    manager = db.scalar(scoped(User, user).where(User.id == account.manager_id))
    year = annual_leave.current_year(db, user)
    return {**employee(account), "email": account.email, "phone": account.phone,
            "leave_days": annual_leave.balance(db, user, user.id, year)["remaining"] if year is not None else None,
            "company": company.name, "demo": company.demo, "manager": manager.name if manager else None}


@api.patch("/me", dependencies=[auth.guard("profile.update")])
def profile(data: s.ProfileInput, db: DB, user: Actor):
    user.account.phone = data.phone
    audit(db, user, "profile", user.id, "UPDATED")
    db.commit()
    return {"ok": True}


@api.get("/overview", dependencies=[auth.guard("overview.read")])
def overview(db: DB, user: Actor, start: date | None = None, end: date | None = None,
             department: int | None = None):
    end = end or today()
    start = start or end - timedelta(days=29)
    if start > end or (end - start).days > 365:
        raise HTTPException(422, "Укажите период до 366 дней")
    if department is not None:
        read(db, visible(Department, user), Department, department)
    return dashboard(db, user, start, end, department)


@api.get("/departments", dependencies=[auth.guard("departments.read")])
def departments(db: DB, user: Actor):
    return [record(row, "name") for row in db.scalars(visible(Department, user).order_by(Department.name))]


@api.post("/departments", status_code=201, dependencies=[auth.guard("departments.create")])
def create_department(data: s.DepartmentInput, db: DB, user: Actor):
    row = organization.create(db, user, data.name, data.description, data.parent_id)
    return {"id": row["id"], "name": row["name"]}


@api.post("/organization/departments", status_code=201, dependencies=[auth.guard("departments.create")])
def create_organization_department(data: s.DepartmentInput, db: DB, user: Actor):
    return organization.create(db, user, data.name, data.description, data.parent_id)


@api.get("/organization/departments", dependencies=[auth.guard("departments.read")])
def organization_departments(db: DB, user: Actor, parent_id: Cursor = None, after: Cursor = None,
                             limit: PageSize = 25, include_archived: bool = False):
    return organization.children(db, user, parent_id, after, limit, include_archived)


@api.get("/organization/chart", dependencies=[auth.guard("departments.read")])
def organization_chart(db: DB, user: Actor, parent_id: Cursor = None, after: Cursor = None,
                       limit: PageSize = 25):
    # One bounded level per request. Clients expand an authorized node on demand.
    return organization.children(db, user, parent_id, after, limit, False)


@api.patch("/organization/departments/{key}", dependencies=[auth.guard("departments.edit")])
def edit_department(key: ObjectId, data: s.DepartmentEdit, db: DB, user: Actor):
    return organization.edit(db, user, key, data)


@api.post("/organization/departments/{key}/preview", dependencies=[auth.guard("departments.structure")])
def preview_department(key: ObjectId, data: s.DepartmentChange, db: DB, user: Actor):
    return organization.structural_change(db, user, key, data, preview=True)


@api.post("/organization/departments/{key}/structure", dependencies=[auth.guard("departments.structure")])
def change_department(key: ObjectId, data: s.DepartmentChange, db: DB, user: Actor):
    return organization.structural_change(db, user, key, data, preview=False)


@api.get("/directory", dependencies=[auth.guard("employees.read")])
def employee_directory(db: DB, user: Actor, q: Annotated[str, Query(max_length=120)] = "",
                       department_id: Cursor = None, after: Cursor = None, limit: PageSize = 24,
                       working_status: Literal["ABSENT", "WORKING", "OFF"] | None = None):
    return organization.directory(db, user, q.strip(), department_id, after, limit, working_status)


@api.get("/directory/{key}", dependencies=[auth.guard("employees.read")])
def directory_profile(key: ObjectId, db: DB, user: Actor):
    row = read(db, people(user), User, key)
    return organization.profile_row(user, row, staff_status(db, user, [row.id])[row.id])


@api.get("/organization/directory-departments", dependencies=[auth.guard("departments.read")])
def directory_departments(db: DB, user: Actor):
    return organization.directory_departments(db, user)


@api.get("/employees", dependencies=[auth.guard("employees.read")])
def employees(db: DB, user: Actor):
    rows = list(db.scalars(people(user).order_by(User.name)))
    statuses = staff_status(db, user, [row.id for row in rows])
    return [{**employee(row), "working_status": statuses[row.id]} for row in rows]


def validate_employee(db, user, data):
    organization.current_department(db, user, data.department_id)
    if user.role == HR and data.role == HR:
        raise HTTPException(403, "Роль HR назначает директор")
    if data.manager_id:
        manager = read(db, scoped(User, user), User, data.manager_id)
        if manager.role not in (DIRECTOR, MANAGER):
            raise HTTPException(403, "Недостаточно прав")


@api.post("/employees", status_code=201, dependencies=[auth.guard("employees.create")])
def create_employee(data: s.EmployeeInput, db: DB, user: Actor):
    organization.lock_graph(db, user)
    validate_employee(db, user, data)
    fields = data.model_dump()
    fields.update(email=data.email.lower(), password="", status="INVITED")
    item = insert(db, user, User, "employee", fields)
    token = issue_invitation(db, item)
    record_event(db, Action.INVITATION_CREATED, user, target_id=item.id)
    db.commit()
    return {**employee(item), "invitation_sent": deliver_invitation(item.email, token)}


@api.get("/employees/{key}/edit", dependencies=[auth.guard("employees.edit")])
def employee_edit(key: int, db: DB, user: Actor):
    item = employee_target(db, user, key)
    return {**employee(item), "email": item.email, "leave_days": item.leave_days}


@api.patch("/employees/{key}", dependencies=[auth.guard("employees.edit")])
def update_employee(key: int, data: s.EmployeeInput, db: DB, user: Actor):
    employee_target(db, user, key)
    organization.lock_graph(db, user)
    item = employee_target(db, user, key, lock=True)
    validate_employee(db, user, data)
    role_changed = item.role != data.role
    identity_changed = item.email != data.email.lower() or role_changed
    organization.check_manager(db, user, item.id, data.manager_id)
    excluded = {"email"} if "leave_days" in data.model_fields_set else {"email", "leave_days"}
    for field, value in data.model_dump(exclude=excluded).items():
        setattr(item, field, value)
    item.email = data.email.lower()
    if identity_changed:
        revoke_identity_tokens(db, item, actor=user)
        record_event(db, Action.ACCOUNT_IDENTITY_CHANGED, user, target_id=item.id)
        if role_changed:
            record_event(db, Action.ROLE_CHANGED, user, target_id=item.id)
    audit(db, user, "employee", key, "UPDATED")
    db.commit()
    return employee(item)


@api.post("/employees/{key}/invitation", dependencies=[auth.guard("employees.invite")])
def replace_employee_invitation(key: int, db: DB, user: Actor):
    item = employee_target(db, user, key, lock=True)
    if item.status != "INVITED":
        raise HTTPException(409, "Приглашение доступно только для приглашённой учётной записи")
    token = issue_invitation(db, item)
    audit(db, user, "employee", key, "INVITATION_REPLACED")
    record_event(db, Action.INVITATION_REPLACED, user, target_id=key)
    db.commit()
    return {"invitation_sent": deliver_invitation(item.email, token)}


@api.delete("/employees/{key}/invitation", dependencies=[auth.guard("employees.invite")])
def cancel_employee_invitation(key: int, db: DB, user: Actor):
    item = employee_target(db, user, key, lock=True)
    if item.status != "INVITED":
        raise HTTPException(409, "Приглашение доступно только для приглашённой учётной записи")
    if cancel_invitation(db, item):
        audit(db, user, "employee", key, "INVITATION_CANCELLED")
        record_event(db, Action.INVITATION_CANCELLED, user, target_id=key)
    db.commit()
    return {"ok": True}


@api.post("/employees/{key}/deactivate", dependencies=[auth.guard("employees.deactivate")])
def deactivate_employee(key: int, db: DB, user: Actor):
    employee_target(db, user, key)
    organization.lock_graph(db, user)
    item = employee_target(db, user, key, lock=True)
    if item.status != "DEACTIVATED":
        item.status = "DEACTIVATED"
        revoke_identity_tokens(db, item, actor=user)
        audit(db, user, "employee", key, "DEACTIVATED")
        record_event(db, Action.ACCOUNT_DEACTIVATED, user, target_id=key)
    db.commit()
    return employee(item)


@api.get("/projects", dependencies=[auth.guard("projects.read")])
def projects(db: DB, user: Actor):
    tasks = list(db.scalars(visible(Task, user).where(Task.status != "CANCELLED")))
    return projects_with_stats(db.scalars(visible(Project, user).order_by(Project.deadline)), tasks, today().isoformat())


@api.post("/projects", status_code=201, dependencies=[auth.guard("projects.create")])
def create_project(data: s.ProjectInput, db: DB, user: Actor):
    organization.lock_graph(db, user)
    organization.current_department(db, user, data.department_id)
    item = insert(db, user, Project, "project", data.model_dump(mode="json"))
    db.commit()
    return project_info(item, [], today().isoformat())


@api.get("/projects/{key}", dependencies=[auth.guard("projects.read")])
def project(key: int, db: DB, user: Actor):
    row = read(db, visible(Project, user), Project, key)
    tasks = list(db.scalars(visible(Task, user).where(Task.project_id == key)))
    return {**project_info(row, [t for t in tasks if t.status != "CANCELLED"], today().isoformat()),
            "tasks": [task(t) for t in tasks]}


@api.get("/tasks", dependencies=[auth.guard("tasks.read")])
def tasks(db: DB, user: Actor):
    return [task(row) for row in db.scalars(visible(Task, user).order_by(Task.deadline, Task.id))]


@api.post("/tasks", status_code=201, dependencies=[auth.guard("tasks.create")])
def create_task(data: s.TaskInput, db: DB, user: Actor):
    read(db, people(user), User, data.user_id)
    read(db, visible(Project, user), Project, data.project_id)
    item = insert(db, user, Task, "task", data.model_dump(mode="json"))
    notify(db, user, item.user_id, f"Назначена задача: {item.name}")
    db.commit()
    return task(item)


@api.get("/tasks/{key}", dependencies=[auth.guard("tasks.read")])
def task_detail(key: int, db: DB, user: Actor):
    row = read(db, visible(Task, user), Task, key)
    return {**task(row), "history": history(db, user, row)}


@api.patch("/tasks/{key}", dependencies=[auth.guard("tasks.update")])
def change_task(key: int, data: s.TaskUpdate, db: DB, user: Actor):
    row = read(db, visible(Task, user), Task, key, lock=True)
    if user.role == EMPLOYEE and (data.status == "CANCELLED" or row.status == "CANCELLED"):
        raise HTTPException(403, "Статус доступен только руководителю")
    if row.status != data.status:
        audit(db, user, "task", key, "STATUS", previous=row.status, status=data.status)
        row.status = data.status
        row.completed_on = today().isoformat() if data.status == "COMPLETED" else None
        db.commit()
    return task(row)


@api.post("/tasks/{key}/comments", status_code=201, dependencies=[auth.guard("tasks.comment")])
def comment(key: int, data: s.Message, db: DB, user: Actor):
    row = read(db, visible(Task, user), Task, key)
    audit(db, user, "task", key, "COMMENT", text=data.text, author=user.account.name)
    if row.user_id != user.id:
        notify(db, user, row.user_id, f"Новый комментарий: {row.name}")
    else:
        creator = db.scalar(scoped(Event, user).where(Event.entity == "task", Event.entity_id == key,
                            Event.action == "CREATED").order_by(Event.id))
        if creator and creator.actor_id not in (None, user.id):
            notify(db, user, creator.actor_id, f"Новый комментарий: {row.name}")
    db.commit()
    return {"ok": True}


request_row = annual_leave.request_row


@api.get("/leave/balance", dependencies=[auth.guard("requests.read")])
def leave_balance(db: DB, user: Actor, year: Annotated[int | None, Query(ge=1, le=9999)] = None):
    period = year if year is not None else annual_leave.current_year(db, user)
    if period is None:
        raise HTTPException(503, "Company leave timezone requires correction")
    return annual_leave.balance(db, user, user.id, period)


@api.get("/leave/preview", dependencies=[auth.guard("requests.submit")])
def leave_preview(db: DB, user: Actor, start: date, end: date):
    return annual_leave.preview(db, user, user.id, start, end)


@api.post("/employees/{key}/leave-entitlements/{year}", status_code=201,
          dependencies=[auth.guard("leave.entitlements.establish")])
def establish_entitlement(key: Annotated[int, Path(ge=1, le=2147483647)],
                          year: Annotated[int, Path(ge=1, le=9999)],
                          data: s.LeaveEntitlementInput, db: DB, user: Actor):
    return annual_leave.establish(db, user, key, year, data.days, data.reason)


@api.get("/leave/review-queue", dependencies=[auth.guard("requests.decide")])
def leave_review_queue(db: DB, user: Actor,
                       before: Annotated[int | None, Query(ge=1, le=2147483647)] = None,
                       limit: Annotated[int, Query(ge=1, le=100)] = 25):
    query = visible(Request, user).where(Request.kind == "LEAVE", Request.subtype == "ANNUAL",
                                         Request.status == "PENDING", Request.user_id != user.id)
    if before is not None:
        query = query.where(Request.id < before)
    rows = list(db.scalars(query.order_by(Request.id.desc()).limit(limit + 1)))
    return {"items": [request_row(row) for row in rows[:limit]],
            "next_cursor": rows[limit - 1].id if len(rows) > limit else None}


@api.get("/requests", dependencies=[auth.guard("requests.read")])
def requests(db: DB, user: Actor):
    return [request_row(row) for row in db.scalars(visible(Request, user).order_by(Request.id.desc()))]


async def save_request(db, user, kind, start, end, subtype, comment, file, key=None, *,
                       expected=None, command_key=None):
    if security.production and (kind == "SICK" or file is not None):
        record_event(db, Action.DOCUMENT_UPLOAD, user, outcome=Outcome.DENIED)
        db.commit()
        raise HTTPException(403, "Medical uploads are disabled in production")
    if annual_leave.annual(kind, subtype) and file is None:
        return await run_in_threadpool(annual_leave.submit, db, user, start, end, comment,
                                       request_id=key, expected=expected, key=command_key)
    await run_in_threadpool(read, db, scoped(User, user), User, user.id, lock=True, no_key_update=True)
    if end < start or (end - start).days > 365:
        raise HTTPException(422, "Проверьте даты заявления")
    row = None
    if key:
        row = read(db, visible(Request, user).where(Request.user_id == user.id), Request, key, lock=True)
        annual_leave.verify_revision(row, expected)
        if annual_leave.annual(row.kind, row.subtype):
            raise HTTPException(409, "Annual leave request type cannot change")
        if row.status != "RETURNED" or row.kind != kind:
            raise HTTPException(409, "Редактировать можно заявление, возвращённое на исправление")
    query = scoped(Request, user).where(Request.user_id == user.id, Request.status.in_(["PENDING", "APPROVED"]),
                                        Request.start <= end.isoformat(), Request.end >= start.isoformat())
    if db.scalar(query.limit(1)):
        raise HTTPException(409, "На эти даты уже есть заявление")
    document = None
    if kind == "SICK" or file is not None:
        try:
            if file is None or kind != "SICK":
                raise HTTPException(422, "A medical document is required only for sick leave")
            document = await documents.verified_upload(file)
        except HTTPException as error:
            outcome = Outcome.ERROR if error.status_code == 503 else Outcome.DENIED
            record_event(db, Action.DOCUMENT_UPLOAD, user, outcome=outcome)
            record_event(db, Action.DOCUMENT_VALIDATION, user, outcome=outcome)
            db.commit()
            raise
    values = dict(start=start.isoformat(), end=end.isoformat(),
                  subtype=subtype if kind == "LEAVE" else "", comment=comment, status="PENDING")
    if row:
        for field, value in values.items():
            setattr(row, field, value)
        row.revision += 1
        audit(db, user, "request", row.id, "RESUBMITTED")
    else:
        row = insert(db, user, Request, "request", dict(user_id=user.id, kind=kind, **values))
    if document:
        stored = documents.publish(db, user, row.id, *document)
        record_event(db, Action.DOCUMENT_UPLOAD, user, target_id=stored.id)
        record_event(db, Action.DOCUMENT_VALIDATION, user, target_id=stored.id)
    for hr in db.scalars(scoped(User, user).where(User.role == HR, User.id != user.id)):
        notify(db, user, hr.id, "Новое заявление на рассмотрение")
    notify(db, user, user.id, "Заявление отправлено")
    db.commit()
    return request_row(row)


@api.post("/requests", status_code=201, dependencies=[auth.guard("requests.submit")])
async def submit(db: DB, user: Actor, kind: Annotated[Literal["LEAVE", "SICK"], Form()],
                 start: Annotated[date, Form()], end: Annotated[date, Form()],
                 subtype: Annotated[Literal["ANNUAL", "UNPAID"], Form()] = "ANNUAL",
                 comment: Annotated[str, Form(max_length=4000)] = "", file: UploadFile | None = File(None),
                 command_key: CommandKey = None):
    return await save_request(db, user, kind, start, end, subtype, comment, file, command_key=command_key)


@api.post("/requests/{key}/resubmit", dependencies=[auth.guard("requests.resubmit")])
async def resubmit(key: int, db: DB, user: Actor, kind: Annotated[Literal["LEAVE", "SICK"], Form()],
                   start: Annotated[date, Form()], end: Annotated[date, Form()],
                   subtype: Annotated[Literal["ANNUAL", "UNPAID"], Form()] = "ANNUAL",
                   comment: Annotated[str, Form(max_length=4000)] = "", file: UploadFile | None = File(None),
                   command_key: CommandKey = None, expected: RequestRevision = None):
    return await save_request(db, user, kind, start, end, subtype, comment, file, key,
                              expected=expected, command_key=command_key)


@api.get("/requests/{key}", dependencies=[auth.guard("requests.read")])
def request_detail(key: int, db: DB, user: Actor):
    row = read(db, visible(Request, user), Request, key)
    state = db.scalar(documents.document_query(user, key).with_only_columns(Document.state))
    return {**request_row(row), "comment": row.comment, "document": state == "AVAILABLE",
            "document_state": state, "history": history(db, user, row),
            "reviews": annual_leave.reviews(db, user, row),
            "reviewer_required": row.status == "PENDING" and annual_leave.annual(row.kind, row.subtype)
            and not annual_leave.has_reviewer(db, user, row.user_id)}


@api.get("/requests/{key}/document", dependencies=[auth.guard("documents.download")])
def download(key: int, db: DB, user: Actor):
    if security.environment == "demo":
        record_event(db, Action.DOCUMENT_DOWNLOAD, user, outcome=Outcome.DENIED)
        db.commit()
        raise HTTPException(404, "Document unavailable")
    document = db.scalar(documents.document_query(user, key).where(Document.state == "AVAILABLE")
                         .with_for_update(read=True, of=Document))
    payload = db.get(DocumentContent, (user.company_id, document.id)) if document else None
    if payload is None:
        record_event(db, Action.DOCUMENT_DOWNLOAD, user, outcome=Outcome.DENIED)
        db.commit()
        raise HTTPException(404, "Document unavailable")
    content, media = payload.content, document.media
    audit(db, user, "document", document.id, "DOWNLOADED")
    record_event(db, Action.DOCUMENT_DOWNLOAD, user, target_id=document.id)
    db.commit()
    return Response(content, media_type=media, headers={
        "Content-Disposition": f'attachment; filename="document.{documents.EXTENSIONS[media]}"',
    })


@api.get("/security/audit", dependencies=[auth.guard("security.audit.read")])
def audit_log(db: DB, user: Actor, before: Annotated[int | None, Query(gt=0, le=2**63 - 1)] = None,
              limit: Annotated[int, Query(ge=1, le=100)] = 50):
    query = select(SecurityEvent).where(SecurityEvent.company_id == user.company_id,
                                        SecurityEvent.resource_type != "DOCUMENT")
    if before is not None:
        query = query.where(SecurityEvent.id < before)
    rows = list(db.scalars(query.order_by(SecurityEvent.id.desc()).limit(limit + 1)))
    fields = ("id", "occurred_at", "actor_id", "event_type", "resource_type", "resource_id", "outcome", "request_id")
    items = [{field: getattr(row, field) for field in fields} for row in rows[:limit]]
    record_event(db, Action.AUDIT_VIEW, user)
    db.commit()
    return {"items": items, "next_before": items[-1]["id"] if len(rows) > limit else None}


@api.post("/requests/{key}/decision", dependencies=[auth.guard("requests.decide")])
def decide(key: int, data: s.Decision, db: DB, user: Actor,
           command_key: CommandKey = None, expected: RequestRevision = None):
    row = read(db, visible(Request, user), Request, key)
    read(db, scoped(User, user), User, row.user_id, lock=True, no_key_update=True)
    row = read(db, visible(Request, user), Request, key, lock=True)
    db.refresh(row)
    if annual_leave.annual(row.kind, row.subtype):
        return annual_leave.decide(db, user, row, data.status, data.reason, expected=expected, key=command_key)
    annual_leave.verify_revision(row, expected)
    if row.user_id == user.id:
        raise HTTPException(403, "Собственное заявление рассматривает другой специалист")
    if row.status != "PENDING":
        raise HTTPException(409, "Решение по заявлению уже принято")
    if data.status != "APPROVED" and not data.reason.strip():
        raise HTTPException(422, "Укажите причину решения")
    if data.status == "APPROVED":
        annual_leave.check_approved_overlap(db, user, row)
    row.status = data.status
    row.revision += 1
    audit(db, user, "request", key, data.status, reason=data.reason)
    notify(db, user, row.user_id, {"APPROVED": "Заявление одобрено", "REJECTED": "Заявление отклонено",
                                 "RETURNED": "Заявление возвращено на исправление"}[data.status])
    db.commit()
    return request_row(row)


@api.get("/schedule", dependencies=[auth.guard("schedule.read")])
def schedule(db: DB, user: Actor, start: date, end: date):
    if end < start or (end - start).days > 62:
        raise HTTPException(422, "Укажите период до 63 дней")
    first, last = start.isoformat(), end.isoformat()
    shifts = db.scalars(visible(Shift, user).where(Shift.day >= first, Shift.day <= last))
    ids = people(user).with_only_columns(User.id)
    return {"shifts": [record(row, "user_id", "day", "kind") for row in shifts],
            "absences": absence(db, user, ids, first, last)}


@api.put("/schedule", dependencies=[auth.guard("schedule.assign")])
def assign_shift(data: s.ShiftInput, db: DB, user: Actor):
    read(db, people(user), User, data.user_id, lock=True)
    day = data.day.isoformat()
    row = db.scalar(visible(Shift, user).where(Shift.user_id == data.user_id, Shift.day == day))
    if row:
        row.kind = data.kind
        audit(db, user, "shift", row.id, "UPDATED")
    else:
        row = insert(db, user, Shift, "shift", data.model_dump(mode="json"))
    notify(db, user, row.user_id, f"Обновлён график на {day}")
    db.commit()
    return record(row, "user_id", "day", "kind")


@api.post("/notifications/deadlines", dependencies=[auth.guard("notifications.generate")])
def deadline_reminders(db: DB, user: Actor):
    day = today()
    due = scoped(Task, user).where(
        Task.user_id == user.id, Task.status.in_(["TODO", "IN_PROGRESS", "IN_REVIEW"]),
        Task.deadline >= day.isoformat(), Task.deadline <= (day + timedelta(days=2)).isoformat(),
    ).order_by(Task.id).with_for_update()
    for item in db.scalars(due):
        sent = scoped(Event, user).where(Event.entity == "task_reminder", Event.entity_id == item.id,
                                        Event.action == "SENT")
        if not db.scalar(sent.limit(1)):
            audit(db, user, "task_reminder", item.id, "SENT")
            notify(db, user, user.id, f"Скоро срок задачи: {item.name}")
    db.commit()
    return {"ok": True}


@api.get("/notifications", dependencies=[auth.guard("notifications.read")])
def notifications(db: DB, user: Actor):
    rows = db.scalars(visible(Notification, user)
                      .order_by(Notification.id.desc()).limit(100))
    return [record(row, "message", "read", "created_at") for row in rows]


@api.patch("/notifications/{key}", dependencies=[auth.guard("notifications.mark_read")])
def mark_read(key: int, db: DB, user: Actor):
    query = visible(Notification, user)
    row = read(db, query, Notification, key)
    row.read = True
    db.commit()
    return {"ok": True}


api.include_router(health.router)
api.include_router(auth.router)
app.include_router(api, prefix="/api")

