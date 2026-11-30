import secrets
import time

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import delete, select
from sqlalchemy.orm import Session as DbSession

from . import mail, schemas
from .config import database, security
from .http_security import cookie_options
from .identity import digest, locked_account, revoke_identity_tokens
from .models import Attempt, Invitation, Session, User
from .policy import ROLES, TenantContext, audit, authorize, require_known_role
from .security_audit import Action, Outcome, record_event

router = APIRouter(prefix="/auth")
hasher = PasswordHasher()
dummy = hasher.hash(secrets.token_urlsafe(24))
cookie = security.cookie_name("enterprise_session")
lifetime = 8 * 3600


@router.get("/csrf")
async def csrf(request: Request):
    return request.state.csrf_response


def issue(db, user, duration, purpose):
    token = secrets.token_urlsafe(32)
    db.add(Session(id=digest(token), user_id=user.id, expires=int(time.time()) + duration,
                   purpose=purpose))
    return token


def current(request: Request, db: DbSession = Depends(database)):
    token = request.cookies.get(cookie)
    if not token:
        raise HTTPException(401, "Войдите в систему")
    authenticated = db.execute(
        select(Session.id, User).join(User, User.id == Session.user_id).where(
            Session.id == digest(token), Session.purpose == "login", Session.expires > time.time(),
            User.status == "ACTIVE",
        )
    ).one_or_none()
    if authenticated is None:
        raise HTTPException(401, "Войдите в систему")
    session_id, user = authenticated
    return TenantContext(user, session_id)


def guard(action: str):
    def check(context: TenantContext = Depends(current), db=Depends(database)):
        try:
            authorize(context, action)
        except HTTPException:
            record_event(db, Action.AUTHORIZATION_DENIED, context, outcome=Outcome.DENIED)
            db.commit()
            raise

    return Depends(check)


def throttle(db, key, limit):
    key = digest(key)
    now = int(time.time())
    values = dict(id=key, count=1, expires=now + 900)
    dialect = db.bind.dialect.name
    if dialect == "postgresql":
        from sqlalchemy.dialects.postgresql import insert
    else:
        from sqlalchemy.dialects.sqlite import insert
    from sqlalchemy import case
    expired = Attempt.expires <= now
    statement = insert(Attempt).values(**values).on_conflict_do_update(
        index_elements=[Attempt.id],
        set_={"count": case((expired, 1), else_=Attempt.count + 1),
              "expires": case((expired, now + 900), else_=Attempt.expires)},
        where=expired | (Attempt.count < limit),
    ).returning(Attempt.count)
    count = db.scalar(statement)
    db.commit()
    if count is None:
        raise HTTPException(429, "Слишком много попыток. Повторите позже.")


@router.post("/login")
def login(data: schemas.Login, request: Request, response: Response, db=Depends(database)):
    email = data.email.lower()
    throttle(db, f"login:{request.client.host}", 50)
    throttle(db, f"account:{email}", 8)
    user = locked_account(db, User.email == email)
    try:
        hasher.verify(user.password if user and user.status == "ACTIVE" else dummy, data.password)
    except VerificationError:
        record_event(db, Action.LOGIN, outcome=Outcome.DENIED)
        db.commit()
        raise HTTPException(401, "Неверный email или пароль") from None
    if not user or user.status != "ACTIVE":
        record_event(db, Action.LOGIN, outcome=Outcome.DENIED)
        db.commit()
        raise HTTPException(401, "Неверный email или пароль")
    if user.role not in ROLES:
        record_event(db, Action.LOGIN, outcome=Outcome.DENIED)
        db.commit()
        require_known_role(user.role)
    if request.cookies.get(cookie):
        db.execute(delete(Session).where(Session.id == digest(request.cookies[cookie])))
    db.execute(delete(Attempt).where(Attempt.id == digest(f"account:{email}")))
    token = issue(db, user, lifetime, "login")
    audit(db, user, "session", user.id, "LOGIN")
    record_event(db, Action.LOGIN, user, target_id=user.id)
    db.commit()
    response.set_cookie(cookie, token, max_age=lifetime, **cookie_options(security))
    return {"ok": True}


@router.post("/logout")
def logout(request: Request, response: Response, db=Depends(database)):
    key = digest(request.cookies.get(cookie, ""))
    account = db.scalar(select(User).join(Session, User.id == Session.user_id).where(
        Session.id == key, Session.purpose == "login", Session.expires > time.time(),
    ))
    removed = db.execute(delete(Session).where(Session.id == key, Session.purpose == "login"))
    if account is not None and removed.rowcount:
        record_event(db, Action.LOGOUT, account, target_id=account.id)
    db.commit()
    response.delete_cookie(cookie, **cookie_options(security))
    response.delete_cookie(security.cookie_name("enterprise_csrf"), **cookie_options(security))
    return {"ok": True}


@router.post("/recover")
def recover(data: schemas.Recovery, request: Request, db=Depends(database)):
    throttle(db, f"reset:{request.client.host}", 8)
    if not mail.configured():
        raise HTTPException(503, "Сброс пароля по почте пока недоступен")
    user = locked_account(db, User.email == data.email.lower())
    if user and user.status == "ACTIVE" and user.role in ROLES:
        db.execute(delete(Session).where(Session.user_id == user.id, Session.purpose == "reset"))
        token = issue(db, user, 1800, "reset")
        db.commit()
        mail.send_link(user.email, "Enterprise OS — сброс пароля", "reset", token, 30)
    return {"ok": True}


@router.post("/reset")
def reset(data: schemas.Reset, db=Depends(database)):
    key = digest(data.token)
    item = db.get(Session, key)
    if not item or item.purpose != "reset" or item.expires <= time.time():
        raise HTTPException(400, "Ссылка недействительна или истекла")
    user = locked_account(db, User.id == item.user_id)
    if user is None or user.status != "ACTIVE" or user.role not in ROLES:
        raise HTTPException(400, "Ссылка недействительна или истекла")
    claimed = db.execute(delete(Session).where(Session.id == key, Session.user_id == user.id,
                                              Session.purpose == "reset", Session.expires > int(time.time())))
    if not claimed.rowcount:
        raise HTTPException(400, "Ссылка недействительна или истекла")
    user.password = hasher.hash(data.password)
    revoke_identity_tokens(db, user, actor=user)
    record_event(db, Action.PASSWORD_CHANGED, user, target_id=user.id)
    audit(db, user, "session", user.id, "RESET")
    db.commit()
    return {"ok": True}


@router.post("/invitations/accept")
def accept_invitation(data: schemas.Reset, db=Depends(database)):
    key = digest(data.token)
    invitation = db.scalar(select(Invitation).where(Invitation.token_hash == key))
    if invitation is None:
        raise HTTPException(400, "Приглашение недействительно или истекло")
    user = locked_account(db, User.id == invitation.user_id)
    if user is None or user.status != "INVITED" or user.role not in ROLES:
        raise HTTPException(400, "Приглашение недействительно или истекло")
    claimed = db.execute(delete(Invitation).where(
        Invitation.user_id == user.id, Invitation.company_id == user.company_id,
        Invitation.email == user.email, Invitation.token_hash == key, Invitation.expires > int(time.time()),
    ))
    if not claimed.rowcount:
        raise HTTPException(400, "Приглашение недействительно или истекло")
    user.password = hasher.hash(data.password)
    user.status = "ACTIVE"
    revoke_identity_tokens(db, user, actor=user)
    record_event(db, Action.INVITATION_ACCEPTED, user, target_id=user.id)
    record_event(db, Action.ACCOUNT_ACTIVATED, user, target_id=user.id)
    audit(db, user, "employee", user.id, "ACTIVATED")
    db.commit()
    return {"ok": True}


@router.post("/password", dependencies=[guard("profile.change_password")])
def change_password(data: schemas.ChangePassword, response: Response,
                    context: TenantContext = Depends(current), db=Depends(database)):
    user = locked_account(db, User.id == context.id, User.company_id == context.company_id)
    session = db.get(Session, context.session_id, populate_existing=True)
    if (user is None or user.status != "ACTIVE" or session is None or session.user_id != user.id
            or session.purpose != "login" or session.expires <= time.time()):
        raise HTTPException(401, "Войдите в систему")
    try:
        hasher.verify(user.password, data.current_password)
    except VerificationError:
        raise HTTPException(403, "Неверный текущий пароль") from None
    user.password = hasher.hash(data.password)
    revoke_identity_tokens(db, user, actor=context)
    record_event(db, Action.PASSWORD_CHANGED, context, target_id=user.id)
    audit(db, context, "session", user.id, "PASSWORD_CHANGED")
    db.commit()
    response.delete_cookie(cookie, **cookie_options(security))
    response.delete_cookie(security.cookie_name("enterprise_csrf"), **cookie_options(security))
    return {"ok": True}

