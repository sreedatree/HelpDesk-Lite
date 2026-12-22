"""Allow authorized staff to triage open and in-progress tickets."""

from alembic import op

revision = "0011_ticket_priority"
down_revision = "0010_linked_followups"
branch_labels = None
depends_on = None


def set_transition_guard(triage_enabled: bool) -> None:
    triage_transition = """
        IF NEW.version = OLD.version + 1 AND OLD.status IN ('open', 'in_progress')
            AND NEW.status = OLD.status
            AND NEW.assignee_id IS NOT DISTINCT FROM OLD.assignee_id
            AND NEW.closed_at IS NOT DISTINCT FROM OLD.closed_at
            AND NEW.priority IS NOT NULL AND NEW.priority IS DISTINCT FROM OLD.priority
        THEN
            RETURN NEW;
        END IF;
    """ if triage_enabled else ""
    priority_guard = """
        AND current_setting('app.role', true) = 'agent'
        AND NEW.priority IS NOT DISTINCT FROM OLD.priority
    """ if triage_enabled else ""
    op.execute(f"""
        CREATE OR REPLACE FUNCTION public.check_agent_ticket_transition() RETURNS trigger
        LANGUAGE plpgsql SET search_path = pg_catalog AS $$
        BEGIN
            {triage_transition}
            IF NEW.version = OLD.version + 1 {priority_guard} AND (
                (OLD.status = 'open' AND OLD.assignee_id IS NULL AND NEW.assignee_id IS NOT NULL
                    AND NEW.status = 'open')
                OR (OLD.status = 'open' AND OLD.assignee_id IS NOT NULL
                    AND NEW.assignee_id = OLD.assignee_id AND NEW.status = 'in_progress')
                OR (OLD.status = 'in_progress' AND OLD.assignee_id IS NOT NULL
                    AND NEW.assignee_id = OLD.assignee_id AND NEW.status = 'closed')
            ) THEN
                RETURN NEW;
            END IF;
            RAISE EXCEPTION 'Invalid staff ticket transition' USING ERRCODE = '23514';
        END;
        $$
    """)
    op.execute("DROP TRIGGER check_agent_ticket_transition ON public.tickets")
    roles = "IN ('agent', 'admin')" if triage_enabled else "= 'agent'"
    op.execute(f"""
        CREATE TRIGGER check_agent_ticket_transition BEFORE UPDATE ON public.tickets
        FOR EACH ROW WHEN (CURRENT_USER = 'helpdesk_app' AND current_setting('app.role', true) {roles})
        EXECUTE FUNCTION public.check_agent_ticket_transition()
    """)


def upgrade() -> None:
    op.execute("GRANT UPDATE (priority) ON public.tickets TO helpdesk_app")
    op.execute("""
        CREATE POLICY staff_set_priority ON public.tickets FOR UPDATE TO helpdesk_app
        USING (
            current_setting('app.role', true) IN ('agent', 'admin')
            AND status IN ('open', 'in_progress') AND deleted_at IS NULL
            AND EXISTS (
                SELECT 1 FROM public.users AS account
                WHERE account.id = NULLIF(current_setting('app.user_id', true), '')::uuid
                  AND account.role = current_setting('app.role', true) AND account.is_active
            )
            AND (
                current_setting('app.role', true) = 'admin'
                OR assignee_id = NULLIF(current_setting('app.user_id', true), '')::uuid
                OR EXISTS (
                    SELECT 1 FROM public.team_members AS member
                    WHERE member.team_id = tickets.team_id
                      AND member.user_id = NULLIF(current_setting('app.user_id', true), '')::uuid
                )
            )
        )
        WITH CHECK (
            current_setting('app.role', true) IN ('agent', 'admin')
            AND status IN ('open', 'in_progress') AND deleted_at IS NULL
        )
    """)
    op.execute("""
        CREATE POLICY record_priority ON public.audit_log FOR INSERT TO helpdesk_app
        WITH CHECK (
            current_setting('app.role', true) IN ('agent', 'admin')
            AND actor_id = NULLIF(current_setting('app.user_id', true), '')::uuid
            AND action = 'ticket_priority_changed'
            AND EXISTS (
                SELECT 1 FROM public.tickets AS ticket
                WHERE ticket.id = audit_log.ticket_id AND ticket.status IN ('open', 'in_progress')
            )
        )
    """)
    set_transition_guard(triage_enabled=True)
    # This trigger runs after the existing transition and cycle guards. The
    # API changes only priority, version and update time.
    op.execute("""
        CREATE FUNCTION public.set_ticket_priority_deadline() RETURNS trigger
        LANGUAGE plpgsql SET search_path = pg_catalog AS $$
        BEGIN
            IF current_setting('app.role', true) IS DISTINCT FROM 'agent'
                AND current_setting('app.role', true) IS DISTINCT FROM 'admin'
            THEN
                RAISE EXCEPTION 'Only staff can change ticket priority' USING ERRCODE = '23514';
            END IF;
            NEW.sla_started_at := COALESCE(OLD.sla_started_at, statement_timestamp());
            NEW.due_at := NEW.sla_started_at + CASE NEW.priority
                WHEN 'high' THEN interval '4 hours'
                WHEN 'normal' THEN interval '24 hours'
                WHEN 'low' THEN interval '72 hours'
            END;
            RETURN NEW;
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER set_ticket_priority_deadline BEFORE UPDATE OF priority ON public.tickets
        FOR EACH ROW WHEN (CURRENT_USER = 'helpdesk_app' AND OLD.priority IS DISTINCT FROM NEW.priority)
        EXECUTE FUNCTION public.set_ticket_priority_deadline()
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER set_ticket_priority_deadline ON public.tickets")
    op.execute("DROP FUNCTION public.set_ticket_priority_deadline()")
    set_transition_guard(triage_enabled=False)
    op.execute("DROP POLICY record_priority ON public.audit_log")
    op.execute("DROP POLICY staff_set_priority ON public.tickets")
    op.execute("REVOKE UPDATE (priority) ON public.tickets FROM helpdesk_app")
