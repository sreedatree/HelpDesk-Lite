"""Let an active requester reopen their own recently closed ticket."""

from alembic import op

revision = "0009_ticket_reopen"
down_revision = "0008_ticket_resolution"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("GRANT UPDATE (cycle_no, cycle_started_at, sla_started_at, due_at) ON public.tickets TO helpdesk_app")
    op.execute("""
        CREATE POLICY requester_reopen ON public.tickets FOR UPDATE TO helpdesk_app
        USING (
            current_setting('app.role', true) = 'requester'
            AND deleted_at IS NULL AND status = 'closed'
            AND requester_id = NULLIF(current_setting('app.user_id', true), '')::uuid
            AND EXISTS (
                SELECT 1 FROM public.users AS account
                WHERE account.id = tickets.requester_id AND account.role = 'requester' AND account.is_active
            )
        )
        WITH CHECK (
            current_setting('app.role', true) = 'requester'
            AND deleted_at IS NULL AND status = 'open' AND closed_at IS NULL
            AND requester_id = NULLIF(current_setting('app.user_id', true), '')::uuid
        )
    """)
    op.execute("""
        CREATE POLICY record_reopening ON public.audit_log FOR INSERT TO helpdesk_app
        WITH CHECK (
            current_setting('app.role', true) = 'requester' AND action = 'ticket_reopened'
            AND actor_id = NULLIF(current_setting('app.user_id', true), '')::uuid
            AND EXISTS (
                SELECT 1 FROM public.tickets AS ticket
                WHERE ticket.id = audit_log.ticket_id AND ticket.requester_id = audit_log.actor_id
                  AND ticket.status = 'open'
            )
        )
    """)
    op.execute("""
        CREATE FUNCTION public.check_ticket_cycle_change() RETURNS trigger
        LANGUAGE plpgsql SET search_path = pg_catalog AS $$
        BEGIN
            IF current_setting('app.role', true) = 'requester' THEN
                IF OLD.status = 'closed' AND NEW.status = 'open'
                    AND OLD.closed_at + interval '168 hours' > statement_timestamp()
                    AND NEW.closed_at IS NULL AND NEW.version = OLD.version + 1
                    AND NEW.cycle_no = OLD.cycle_no + 1
                    AND NEW.assignee_id IS NOT DISTINCT FROM OLD.assignee_id
                THEN
                    RETURN NEW;
                END IF;
            ELSIF ROW(NEW.cycle_no, NEW.cycle_started_at, NEW.sla_started_at, NEW.due_at)
                IS NOT DISTINCT FROM ROW(OLD.cycle_no, OLD.cycle_started_at, OLD.sla_started_at, OLD.due_at)
            THEN
                RETURN NEW;
            END IF;
            RAISE EXCEPTION 'Invalid ticket cycle change' USING ERRCODE = '23514';
        END;
        $$
    """)
    op.execute("DROP TRIGGER check_agent_ticket_transition ON public.tickets")
    op.execute("""
        CREATE TRIGGER check_agent_ticket_transition BEFORE UPDATE ON public.tickets
        FOR EACH ROW WHEN (CURRENT_USER = 'helpdesk_app' AND current_setting('app.role', true) = 'agent')
        EXECUTE FUNCTION public.check_agent_ticket_transition()
    """)
    op.execute("""
        CREATE TRIGGER check_ticket_cycle_change BEFORE UPDATE ON public.tickets
        FOR EACH ROW WHEN (CURRENT_USER = 'helpdesk_app')
        EXECUTE FUNCTION public.check_ticket_cycle_change()
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER check_ticket_cycle_change ON public.tickets")
    op.execute("DROP FUNCTION public.check_ticket_cycle_change()")
    op.execute("DROP TRIGGER check_agent_ticket_transition ON public.tickets")
    op.execute("""
        CREATE TRIGGER check_agent_ticket_transition BEFORE UPDATE ON public.tickets
        FOR EACH ROW WHEN (CURRENT_USER = 'helpdesk_app')
        EXECUTE FUNCTION public.check_agent_ticket_transition()
    """)
    op.execute("DROP POLICY record_reopening ON public.audit_log")
    op.execute("DROP POLICY requester_reopen ON public.tickets")
    op.execute("REVOKE UPDATE (cycle_no, cycle_started_at, sla_started_at, due_at) ON public.tickets FROM helpdesk_app")
