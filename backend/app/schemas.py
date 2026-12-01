from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, EmailStr, Field, StringConstraints

Name = Annotated[str, StringConstraints(min_length=1, max_length=160, strip_whitespace=True)]
Description = Annotated[str, Field(max_length=4000)]
Password = Annotated[str, Field(min_length=12, max_length=128)]
Status = Literal["TODO", "IN_PROGRESS", "IN_REVIEW", "COMPLETED", "CANCELLED"]


class Login(BaseModel):
    email: EmailStr
    password: Annotated[str, Field(max_length=128)]


class Recovery(BaseModel):
    email: EmailStr


class Reset(BaseModel):
    token: Annotated[str, Field(min_length=32, max_length=100)]
    password: Password


class ChangePassword(BaseModel):
    current_password: Annotated[str, Field(max_length=128)]
    password: Password


class DepartmentInput(BaseModel):
    name: Name
    description: Annotated[str, Field(max_length=1000)] = ""
    parent_id: Annotated[int | None, Field(ge=1, le=2147483647)] = None


class DepartmentEdit(BaseModel):
    name: Name
    description: Annotated[str, Field(max_length=1000)] = ""
    revision: Annotated[int, Field(ge=1, le=2147483647)]


class DepartmentChange(BaseModel):
    action: Literal["reparent", "archive"]
    parent_id: Annotated[int | None, Field(ge=1, le=2147483647)] = None
    revision: Annotated[int, Field(ge=1, le=2147483647)]


class EmployeeInput(BaseModel):
    name: Name
    email: EmailStr
    role: Literal["HR", "MANAGER", "EMPLOYEE"] = "EMPLOYEE"
    department_id: int
    manager_id: int | None = None
    position: Annotated[str, Field(max_length=120)]
    leave_days: Annotated[int, Field(ge=0, le=365)] = 24


class ProfileInput(BaseModel):
    phone: Annotated[str, Field(max_length=40)]


class ProjectInput(BaseModel):
    name: Name
    description: Description = ""
    deadline: date
    department_id: int


class TaskInput(BaseModel):
    name: Name
    description: Description = ""
    deadline: date
    priority: Literal["LOW", "MEDIUM", "HIGH"]
    user_id: int
    project_id: int


class TaskUpdate(BaseModel):
    status: Status


class Message(BaseModel):
    text: Annotated[str, Field(min_length=1, max_length=4000)]


class Decision(BaseModel):
    status: Literal["APPROVED", "REJECTED", "RETURNED"]
    reason: Description = ""


class LeaveEntitlementInput(BaseModel):
    days: Annotated[int, Field(strict=True, ge=0, le=366)]
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=400)]


class ShiftInput(BaseModel):
    user_id: int
    day: date
    kind: Literal["DAY", "NIGHT", "OFF"]

