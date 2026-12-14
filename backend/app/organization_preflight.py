"""Aggregate-only, read-only organization diagnostics for the 0007 schema."""
import json
import sys
from collections import Counter

from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from .models import department_name_key
from .settings import ConfigurationError, database_url
from .tenant_preflight import PHASE_ONE_LINKS


def inspect_legacy(db):
    names = Counter((company, department_name_key(name))
                    for company, name in db.execute(text("SELECT company_id, name FROM departments")))
    accounts = {(row.company_id, row.id): row for row in db.execute(text(
        "SELECT company_id, id, manager_id, department_id, role, status, position FROM users"
    ))}
    cycles, checked = set(), set()
    for key in accounts:
        path = {}
        cursor = key
        while cursor in accounts and cursor not in checked and cursor not in path:
            path[cursor] = len(path)
            cursor = (cursor[0], accounts[cursor].manager_id)
        if cursor in path:
            cycles.update(member for member, index in path.items() if index >= path[cursor])
        checked.update(path)
    counts = {link.name: db.scalar(text(link.count_sql())) for link in PHASE_ONE_LINKS}
    counts.update(
        duplicate_root_name_groups=sum(n > 1 for n in names.values()),
        empty_root_names=sum(n for (_, key), n in names.items() if not key),
        accounts_in_manager_cycles=len(cycles),
        inactive_manager_references=sum(
            accounts[ref].status != "ACTIVE" for row in accounts.values()
            if (ref := (row.company_id, row.manager_id)) in accounts),
        incompatible_manager_roles=sum(
            accounts[ref].role not in ("DIRECTOR", "MANAGER") for row in accounts.values()
            if (ref := (row.company_id, row.manager_id)) in accounts),
        unassigned_accounts=sum(row.department_id is None for row in accounts.values()),
        blank_legacy_titles=sum(not row.position.strip() for row in accounts.values()),
    )
    return counts


def main():
    try:
        url = database_url()
        if url.get_backend_name() != "postgresql":
            raise ConfigurationError("Use PostgreSQL for organization preflight")
        engine = create_engine(url, hide_parameters=True)
        try:
            with engine.begin() as db:
                db.exec_driver_sql("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
                counts = inspect_legacy(db)
        finally:
            engine.dispose()
    except (ConfigurationError, SQLAlchemyError, ImportError):
        print("Organization preflight could not read the legacy schema.", file=sys.stderr)
        return 2
    print(json.dumps(counts, sort_keys=True))
    return int(any(counts.values()))


if __name__ == "__main__":
    raise SystemExit(main())
