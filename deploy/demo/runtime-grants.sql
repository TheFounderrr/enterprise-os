\set ON_ERROR_STOP on
BEGIN;

GRANT USAGE ON SCHEMA public TO enterprise_runtime_limited;
GRANT SELECT ON public.alembic_version, public.companies, public.leave_settings,
    public.documents TO enterprise_runtime_limited;
GRANT SELECT, INSERT, UPDATE ON public.departments, public.users, public.projects,
    public.tasks, public.requests, public.leave_entitlements, public.shifts,
    public.notifications TO enterprise_runtime_limited;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.sessions, public.invitations,
    public.login_attempts TO enterprise_runtime_limited;
GRANT SELECT, INSERT ON public.leave_usage, public.leave_reviews, public.leave_commands,
    public.audit_events, public.security_events, public.department_parent_changes
    TO enterprise_runtime_limited;
GRANT USAGE ON SEQUENCE public.departments_id_seq, public.users_id_seq,
    public.projects_id_seq, public.tasks_id_seq, public.requests_id_seq, public.shifts_id_seq,
    public.notifications_id_seq, public.leave_reviews_id_seq, public.audit_events_id_seq,
    public.security_events_id_seq, public.department_parent_changes_id_seq
    TO enterprise_runtime_limited;

COMMIT;
