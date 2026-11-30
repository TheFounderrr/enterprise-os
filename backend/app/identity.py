import hashlib
import secrets
import time

from sqlalchemy import delete, select

from . import mail
from .models import Invitation, Session, User
from .security_audit import Action, record_event

INVITATION_MINUTES = 24 * 60


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def locked_account(db, *filters):
    return db.scalar(select(User).where(*filters).with_for_update().execution_options(populate_existing=True))


def cancel_invitation(db, account):
    return db.execute(delete(Invitation).where(Invitation.user_id == account.id)).rowcount > 0


def revoke_identity_tokens(db, account, *, actor):
    revoked = db.execute(delete(Session).where(Session.user_id == account.id))
    if revoked.rowcount:
        record_event(db, Action.SESSION_REVOKED, actor, target_id=account.id)
    cancel_invitation(db, account)


def issue_invitation(db, account):
    # The caller owns the account row lock, or has just inserted the account.
    cancel_invitation(db, account)
    token = secrets.token_urlsafe(32)
    db.add(Invitation(user_id=account.id, company_id=account.company_id, email=account.email,
                      token_hash=digest(token), expires=int(time.time()) + INVITATION_MINUTES * 60))
    return token


def deliver_invitation(email, token):
    return mail.send_link(email, "Enterprise OS — приглашение", "invite", token, INVITATION_MINUTES)
