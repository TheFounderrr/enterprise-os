"""Tenant-scoped organization reads and serialized graph writes."""
from fastapi import HTTPException
from sqlalchemy import or_, text
from sqlalchemy.exc import OperationalError

from .models import Department, DepartmentParentChange, Project, Request, Shift, User, department_name_key, now
from .policy import PEOPLE_ADMIN, audit, authorize, people, read, scoped
from .services import employee, record, staff_status, today


def lock_graph(db, actor):
    if db.bind.dialect.name == "postgresql":
        acquired = db.scalar(text("SELECT pg_try_advisory_xact_lock(681113, :tenant)"),
                             {"tenant": actor.company_id})
        if not acquired:
            raise HTTPException(409, "Another organization update is in progress")
        query = scoped(User, actor).where(User.id == actor.id).with_for_update(read=True, nowait=True)
        try:
            account = db.scalar(query.execution_options(populate_existing=True))
        except OperationalError as error:
            if getattr(error.orig, "sqlstate", None) == "55P03":
                raise HTTPException(409, "Account authorization is being updated") from None
            raise
        if account is None or account.status != "ACTIVE" or account.role != actor.role:
            raise HTTPException(403, "Account authorization changed")


def current_department(db, actor, key):
    row = read(db, scoped(Department, actor), Department, key)
    if row.archived_at is not None:
        raise HTTPException(409, "Department is archived")
    return row


def check_manager(db, actor, target, manager_id):
    visited = {target}
    while manager_id is not None:
        if manager_id in visited:
            raise HTTPException(409, "Reporting relationship would contain a cycle")
        visited.add(manager_id)
        manager_id = read(db, scoped(User, actor), User, manager_id).manager_id


def department_row(row, actor):
    if actor.role not in PEOPLE_ADMIN:
        return record(row, "name")
    return record(row, "name", "description", "parent_id", "revision", "archived_at", "legacy_observed")


def department_scope(actor):
    query = scoped(Department, actor)
    if actor.role not in PEOPLE_ADMIN:
        query = query.where(Department.id.in_(people(actor).with_only_columns(User.department_id)))
    return query


def page(db, query, model, after, limit, serialize):
    if after is not None:
        query = query.where(model.id > after)
    rows = list(db.scalars(query.order_by(model.id).limit(limit + 1)))
    return {"items": [serialize(row) for row in rows[:limit]],
            "next_cursor": rows[limit - 1].id if len(rows) > limit else None}


def children(db, actor, parent, after, limit, archived):
    query = department_scope(actor)
    if actor.role in PEOPLE_ADMIN:
        if parent is not None:
            read(db, query, Department, parent)
        query = query.where(Department.parent_id == parent)
    elif parent is not None:
        read(db, query, Department, parent)
        return {"items": [], "next_cursor": None}
    if not archived:
        query = query.where(Department.archived_at.is_(None))
    return page(db, query, Department, after, limit, lambda row: department_row(row, actor))


def profile_row(actor, account, status):
    result = {**employee(account), "working_status": status}
    if actor.role not in PEOPLE_ADMIN and account.manager_id != actor.id:
        result["manager_id"] = None
    return result


def directory(db, actor, term, department, after, limit, working_status=None):
    query = people(actor)
    if department is not None:
        read(db, department_scope(actor), Department, department)
        query = query.where(User.department_id == department)
    if term:
        query = query.where(or_(User.name.icontains(term, autoescape=True),
                                User.position.icontains(term, autoescape=True)))
    if working_status:
        day = today().isoformat()
        absent = scoped(Request, actor).where(Request.user_id == User.id, Request.status == "APPROVED",
                                               Request.start <= day, Request.end >= day).exists()
        working = scoped(Shift, actor).where(Shift.user_id == User.id, Shift.day == day,
                                            Shift.kind != "OFF").exists()
        query = query.where({"ABSENT": absent, "WORKING": ~absent & working, "OFF": ~absent & ~working}[working_status])
    result = page(db, query, User, after, limit, lambda row: row)
    statuses = staff_status(db, actor, [row.id for row in result["items"]])
    result["items"] = [profile_row(actor, row, statuses[row.id]) for row in result["items"]]
    return result


def directory_departments(db, actor):
    return [record(row, "name") for row in db.scalars(department_scope(actor).order_by(Department.id))]


def change_record(db, actor, row):
    db.add(DepartmentParentChange(company_id=actor.company_id, department_id=row.id,
                                  parent_id=row.parent_id, actor_id=actor.id, revision=row.revision))


def name_conflict(db, actor, name, parent, exclude=None):
    query = scoped(Department, actor).where(Department.parent_id == parent,
        Department.name_key == department_name_key(name), Department.archived_at.is_(None))
    if exclude is not None:
        query = query.where(Department.id != exclude)
    return db.scalar(query.limit(1)) is not None


def create(db, actor, name, description, parent):
    authorize(actor, "departments.structure" if parent is not None else "departments.create")
    lock_graph(db, actor)
    if parent is not None:
        current_department(db, actor, parent)
    if name_conflict(db, actor, name, parent):
        raise HTTPException(409, "A department with this name already exists here")
    row = Department(company_id=actor.company_id, name=name, description=description, parent_id=parent)
    db.add(row)
    db.flush()
    change_record(db, actor, row)
    audit(db, actor, "department", row.id, "CREATED", parent_id=parent)
    db.commit()
    return department_row(row, actor)


def edit(db, actor, key, data):
    lock_graph(db, actor)
    row = current_department(db, actor, key)
    require_revision(row, data.revision)
    if name_conflict(db, actor, data.name, row.parent_id, row.id):
        raise HTTPException(409, "A department with this name already exists here")
    row.name, row.description = data.name, data.description
    row.revision += 1
    audit(db, actor, "department", row.id, "UPDATED", revision=row.revision)
    db.commit()
    return department_row(row, actor)


def require_revision(row, revision):
    if row.revision != revision:
        raise HTTPException(409, "Department changed. Refresh and try again.")


def blockers(db, actor, row, action, parent):
    if action == "archive":
        dependencies = {
            "active_or_unresolved_accounts": scoped(User, actor).where(
                User.department_id == row.id, User.status != "DEACTIVATED"),
            "active_children": scoped(Department, actor).where(
                Department.parent_id == row.id, Department.archived_at.is_(None)),
            "projects": scoped(Project, actor).where(Project.department_id == row.id),
        }
        return [name for name, query in dependencies.items() if db.scalar(query.limit(1)) is not None]
    if parent is not None:
        visited = {row.id}
        ancestor = parent
        while ancestor is not None:
            if ancestor in visited:
                return ["cycle"]
            visited.add(ancestor)
            ancestor = current_department(db, actor, ancestor).parent_id
    return ["duplicate_sibling_name"] if name_conflict(db, actor, row.name, parent, row.id) else []


def structural_change(db, actor, key, data, *, preview):
    if not preview:
        lock_graph(db, actor)
    row = current_department(db, actor, key)
    require_revision(row, data.revision)
    problems = blockers(db, actor, row, data.action, data.parent_id)
    if preview:
        return {"revision": row.revision, "blockers": problems}
    if problems:
        raise HTTPException(409, {"message": "Department change blocked", "blockers": problems})
    previous = row.parent_id
    if data.action == "reparent" and previous == data.parent_id:
        return department_row(row, actor)
    row.revision += 1
    if data.action == "archive":
        row.archived_at = now()
    else:
        row.parent_id = data.parent_id
    change_record(db, actor, row)
    audit(db, actor, "department", row.id, data.action.upper(), previous_parent_id=previous,
          parent_id=row.parent_id, revision=row.revision)
    db.commit()
    return department_row(row, actor)
