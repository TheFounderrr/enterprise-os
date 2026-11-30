"""Operator-only company and initial director provisioning."""

import argparse

from pydantic import BaseModel, EmailStr, ValidationError
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from .config import Database
from .identity import deliver_invitation, issue_invitation, locked_account
from .models import Company, User
from .schemas import Name
from .security_audit import Action, record_event


class ProvisionInput(BaseModel):
    company: Name
    director: Name
    email: EmailStr


def provision_company(db, data: ProvisionInput):
    company = Company(name=data.company)
    db.add(company)
    db.flush()
    director = User(company_id=company.id, name=data.director, email=data.email.lower(),
                    role="DIRECTOR", status="INVITED", password="")
    db.add(director)
    db.flush()
    record_event(db, Action.INVITATION_CREATED, tenant_id=company.id, target_id=director.id)
    return issue_invitation(db, director)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--company", required=True)
    parser.add_argument("--director")
    parser.add_argument("--email", required=True)
    parser.add_argument("--resend", action="store_true", help="Replace the invitation for the invited director.")
    args = parser.parse_args()
    try:
        data = ProvisionInput(company=args.company, director=args.director or "Director", email=args.email)
    except ValidationError:
        parser.error("Invalid company, director name, or email.")
    if not args.resend and not args.director:
        parser.error("--director is required when creating a company.")
    email = data.email.lower()
    try:
        with Database.begin() as db:
            if args.resend:
                company_id = db.scalar(select(Company.id).where(Company.name == data.company))
                director = locked_account(db, User.company_id == company_id, User.email == email,
                                          User.role == "DIRECTOR", User.status == "INVITED")
                if director is None:
                    parser.exit(1, "No matching invited director.\n")
                token = issue_invitation(db, director)
                record_event(db, Action.INVITATION_REPLACED, tenant_id=company_id, target_id=director.id)
            else:
                token = provision_company(db, data)
    except SQLAlchemyError:
        parser.exit(1, "Provisioning transaction failed. Check database access and uniqueness.\n")
    if deliver_invitation(email, token):
        print("Director invitation sent.")
    else:
        print("Database changes committed. Invitation delivery failed. Configure SMTP and use --resend.")


if __name__ == "__main__":
    main()
