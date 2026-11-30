"""Read-only aggregate diagnostics for PostgreSQL tenant integrity."""

import json
import sys
from typing import NamedTuple

from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from .settings import ConfigurationError, database_url


class TenantLink(NamedTuple):
    name: str
    child: str
    column: str
    parent: str

    def count_sql(self):
        # Identifiers come exclusively from fixed schema definitions below.
        return (
            f"SELECT count(*) FROM {self.child} AS child "
            f"LEFT JOIN {self.parent} AS parent "
            f"ON parent.id = child.{self.column} AND parent.company_id = child.company_id "
            f"WHERE child.{self.column} IS NOT NULL AND parent.id IS NULL"
        )


# These three definitions are also used by revision 0002. Keep them stable.
PHASE_ONE_LINKS = (
    TenantLink("fk_users_company_department", "users", "department_id", "departments"),
    TenantLink("fk_users_company_manager", "users", "manager_id", "users"),
    TenantLink("fk_projects_company_department", "projects", "department_id", "departments"),
)

# These definitions are used by revision 0003. Keep them stable.
PHASE_TWO_LINKS = (
    TenantLink("fk_tasks_company_user", "tasks", "user_id", "users"),
    TenantLink("fk_tasks_company_project", "tasks", "project_id", "projects"),
    TenantLink("fk_requests_company_user", "requests", "user_id", "users"),
    TenantLink("fk_documents_company_request", "documents", "request_id", "requests"),
    TenantLink("fk_shifts_company_user", "shifts", "user_id", "users"),
    TenantLink("fk_notifications_company_user", "notifications", "user_id", "users"),
    TenantLink("fk_audit_events_company_actor", "audit_events", "actor_id", "users"),
)
TENANT_LINKS = PHASE_ONE_LINKS + PHASE_TWO_LINKS


def migration_check_sql(links):
    """Build a PostgreSQL check for use after the migration locks the tables."""
    checks = "\n".join(
        f"SELECT ({link.count_sql()}) INTO violations; "
        f"IF violations > 0 THEN findings := array_append(findings, "
        f"'{link.name}=' || CAST(violations AS text)); END IF;"
        for link in links
    )
    return f"""
DO $tenant_check$
DECLARE
    violations bigint;
    findings text[] := ARRAY[]::text[];
BEGIN
    {checks}
    IF cardinality(findings) > 0 THEN
        RAISE EXCEPTION USING MESSAGE =
            'Tenant integrity preflight failed: ' || array_to_string(findings, ', ');
    END IF;
END;
$tenant_check$
"""


def violation_counts(connection):
    counts = {link.name: connection.scalar(text(link.count_sql())) for link in TENANT_LINKS}
    counts["ck_users_known_role"] = connection.scalar(text(
        "SELECT count(*) FROM users WHERE role IS NULL "
        "OR role NOT IN ('DIRECTOR', 'HR', 'MANAGER', 'EMPLOYEE')"
    ))
    return counts


def main():
    try:
        url = database_url()
        if url.get_backend_name() != "postgresql":
            raise ConfigurationError("Tenant integrity preflight requires PostgreSQL.")
        engine = create_engine(url)
        try:
            with engine.begin() as connection:
                connection.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
                counts = violation_counts(connection)
        finally:
            engine.dispose()
    except (ConfigurationError, SQLAlchemyError, ImportError):
        print("Tenant integrity preflight could not run. Check PostgreSQL connectivity, schema and read permissions.",
              file=sys.stderr)
        return 2
    print(json.dumps(counts, sort_keys=True))
    return int(any(counts.values()))


if __name__ == "__main__":
    raise SystemExit(main())
