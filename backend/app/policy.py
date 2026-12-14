from dataclasses import dataclass, field

from fastapi import HTTPException
from sqlalchemy import select

from .models import Department, Event, Notification, Project, Request, Shift, Task, Tenant, User

DIRECTOR, HR, MANAGER, EMPLOYEE = "DIRECTOR", "HR", "MANAGER", "EMPLOYEE"
ROLES = frozenset((DIRECTOR, HR, MANAGER, EMPLOYEE))
PEOPLE_ADMIN = frozenset((DIRECTOR, HR))

PERMISSIONS = {
    "profile.read": ROLES,
    "profile.update": ROLES,
    "overview.read": ROLES,
    "departments.read": ROLES,
    "departments.create": PEOPLE_ADMIN,
    "departments.edit": PEOPLE_ADMIN,
    "departments.structure": frozenset((DIRECTOR,)),
    "employees.read": ROLES,
    "employees.create": PEOPLE_ADMIN,
    "employees.edit": PEOPLE_ADMIN,
    "employees.invite": PEOPLE_ADMIN,
    "employees.deactivate": PEOPLE_ADMIN,
    "profile.change_password": ROLES,
    "projects.read": ROLES,
    "projects.create": frozenset((DIRECTOR,)),
    "tasks.read": ROLES,
    "tasks.create": frozenset((DIRECTOR, MANAGER)),
    "tasks.update": frozenset((DIRECTOR, MANAGER, EMPLOYEE)),
    "tasks.comment": ROLES,
    "requests.read": ROLES,
    "requests.submit": ROLES,
    "requests.resubmit": ROLES,
    "requests.decide": frozenset((HR,)),
    "leave.entitlements.establish": frozenset((HR,)),
    "documents.download": ROLES,
    "security.audit.read": frozenset((DIRECTOR,)),
    "schedule.read": ROLES,
    "schedule.assign": frozenset((DIRECTOR, HR, MANAGER)),
    "notifications.read": ROLES,
    "notifications.mark_read": ROLES,
    "notifications.generate": ROLES,
}


def require_known_role(role):
    if role not in ROLES:
        raise HTTPException(403, "Недостаточно прав")


@dataclass(frozen=True, slots=True)
class TenantContext:
    account: User = field(repr=False)
    session_id: str = field(repr=False)
    id: int = field(init=False)
    company_id: int = field(init=False)
    role: str = field(init=False)
    department_id: int | None = field(init=False)

    def __post_init__(self):
        if self.account.status != "ACTIVE":
            raise HTTPException(401, "Войдите в систему")
        require_known_role(self.account.role)
        object.__setattr__(self, "id", self.account.id)
        object.__setattr__(self, "company_id", self.account.company_id)
        object.__setattr__(self, "role", self.account.role)
        object.__setattr__(self, "department_id", self.account.department_id)


def authorize(context: TenantContext, action: str):
    if context.role not in PERMISSIONS.get(action, ()):
        raise HTTPException(403, "Недостаточно прав")


def scoped(model, user):
    if not isinstance(user, TenantContext) or not issubclass(model, Tenant):
        raise HTTPException(403, "Недостаточно прав")
    return select(model).where(model.company_id == user.company_id)


def people(user):
    query = scoped(User, user)
    if user.role in PEOPLE_ADMIN:
        return query
    if user.role == EMPLOYEE:
        return query.where(User.id == user.id)
    if user.role == MANAGER:
        return query.where((User.manager_id == user.id) | (User.id == user.id))
    raise HTTPException(403, "Недостаточно прав")


def visible(model, user):
    if model is User:
        return people(user)
    query = scoped(model, user)
    if model is Department:
        return query
    if model in (Task, Shift):
        team = people(user).with_only_columns(User.id)
        return query.where(model.user_id.in_(team))
    if model is Request:
        return query if user.role == HR else query.where(Request.user_id == user.id)
    if model is Notification:
        return query.where(Notification.user_id == user.id)
    if model is Project:
        if user.role in PEOPLE_ADMIN:
            return query
        assigned = visible(Task, user).with_only_columns(Task.project_id)
        return query.where((Project.id.in_(assigned)) | (Project.department_id == user.department_id))
    raise HTTPException(403, "Недостаточно прав")


def employee_target(db, user, key, *, lock=False):
    item = read(db, scoped(User, user), User, key, lock=lock)
    if item.role == DIRECTOR or item.id == user.id or (user.role == HR and item.role == HR):
        raise HTTPException(403, "Этот профиль защищён")
    return item


def history_events(user, subject):
    model = type(subject)
    if model not in (Task, Request):
        raise HTTPException(403, "Недостаточно прав")
    permitted = visible(model, user).with_only_columns(model.id).where(model.id == subject.id)
    return scoped(Event, user).where(
        Event.entity == ("task" if model is Task else "request"), Event.entity_id.in_(permitted)
    )


def read(db, query, model, key, *, lock=False, no_key_update=False):
    query = query.where(model.id == key)
    item = db.scalar(query.with_for_update(key_share=no_key_update).execution_options(populate_existing=True)
                     if lock else query)
    if item is None:
        raise HTTPException(404, "Запись не найдена")
    return item


def audit(db, user, entity, key, action, **detail):
    db.add(Event(company_id=user.company_id, actor_id=user.id, entity=entity,
                 entity_id=key, action=action, detail=detail))


def notify(db, user, recipient, message):
    db.add(Notification(company_id=user.company_id, user_id=recipient, message=message))

