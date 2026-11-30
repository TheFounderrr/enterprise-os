from contextvars import ContextVar
from enum import Enum
from uuid import uuid4

from .models import SecurityEvent

request_id = ContextVar("security_request_id", default=None)


class Outcome(str, Enum):
    SUCCESS = "SUCCESS"
    DENIED = "DENIED"
    ERROR = "ERROR"


class Action(Enum):
    LOGIN = ("LOGIN", "ACCOUNT")
    LOGOUT = ("LOGOUT", "ACCOUNT")
    SESSION_REVOKED = ("SESSION_REVOKED", "ACCOUNT")
    PASSWORD_CHANGED = ("PASSWORD_CHANGED", "ACCOUNT")
    ACCOUNT_ACTIVATED = ("ACCOUNT_ACTIVATED", "ACCOUNT")
    ACCOUNT_DEACTIVATED = ("ACCOUNT_DEACTIVATED", "ACCOUNT")
    ACCOUNT_IDENTITY_CHANGED = ("ACCOUNT_IDENTITY_CHANGED", "ACCOUNT")
    ROLE_CHANGED = ("ROLE_CHANGED", "ACCOUNT")
    LEAVE_ENTITLEMENT_ESTABLISHED = ("LEAVE_ENTITLEMENT_ESTABLISHED", "ACCOUNT")
    INVITATION_CREATED = ("INVITATION_CREATED", "ACCOUNT")
    INVITATION_REPLACED = ("INVITATION_REPLACED", "ACCOUNT")
    INVITATION_ACCEPTED = ("INVITATION_ACCEPTED", "ACCOUNT")
    INVITATION_CANCELLED = ("INVITATION_CANCELLED", "ACCOUNT")
    AUTHORIZATION_DENIED = ("AUTHORIZATION_DENIED", "PERMISSION")
    DOCUMENT_UPLOAD = ("DOCUMENT_UPLOAD", "DOCUMENT")
    DOCUMENT_VALIDATION = ("DOCUMENT_VALIDATION", "DOCUMENT")
    DOCUMENT_DOWNLOAD = ("DOCUMENT_DOWNLOAD", "DOCUMENT")
    DOCUMENT_DELETED = ("DOCUMENT_DELETED", "DOCUMENT")
    AUDIT_VIEW = ("AUDIT_VIEW", "AUDIT")
    AUDIT_RETENTION = ("AUDIT_RETENTION", "AUDIT")


def record_event(db, action: Action, actor=None, *, tenant_id=None, target_id=None, outcome=Outcome.SUCCESS):
    event_type, resource_type = action.value
    db.add(SecurityEvent(
        company_id=actor.company_id if actor else tenant_id, actor_id=actor.id if actor else None,
        event_type=event_type, resource_type=resource_type, resource_id=target_id, outcome=outcome.value,
        request_id=request_id.get() or uuid4().hex,
    ))
