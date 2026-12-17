"""Allow assigned agents to start work on open tickets."""

from alembic import op

revision = "0007_start_work"
down_revision = "0006_ticket_claim"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("GRANT UPDATE (status) ON public.tickets TO helpdesk_app")
    op.execute("""
        CREATE POLICY agent_start_work ON public.tickets FOR UPDATE TO helpdesk_app
        USING (
            current_setting('app.role', true) = 'agent'
            AND deleted_at IS NULL AND status = 'open'
            AND assignee_id = NULLIF(current_setting('app.user_id', true), '')::uuid
            AND EXISTS (
                SELECT 1 FROM public.users AS account
                WHERE account.id = tickets.assignee_id
                  AND account.role = 'agent' AND account.is_active
            )
        )
        WITH CHECK (
            current_setting('app.role', true) = 'agent'
            AND deleted_at IS NULL AND status = 'in_progress'
            AND assignee_id = NULLIF(current_setting('app.user_id', true), '')::uuid
        )
    """)
    # The claim and start policies are permissive. Guard their old/new row
    # combinations so those policies cannot be mixed into a single transition.
    op.execute("""
        CREATE FUNCTION public.check_agent_ticket_transition() RETURNS trigger
        LANGUAGE plpgsql SET search_path = pg_catalog AS $$
        BEGIN
            IF OLD.status = 'open' AND NEW.version = OLD.version + 1 AND (
                (OLD.assignee_id IS NULL AND NEW.assignee_id IS NOT NULL AND NEW.status = 'open')
                OR
                (OLD.assignee_id IS NOT NULL AND NEW.assignee_id = OLD.assignee_id AND NEW.status = 'in_progress')
            ) THEN
                RETURN NEW;
            END IF;
            RAISE EXCEPTION 'Invalid agent ticket transition' USING ERRCODE = '23514';
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER check_agent_ticket_transition BEFORE UPDATE ON public.tickets
        FOR EACH ROW WHEN (CURRENT_USER = 'helpdesk_app')
        EXECUTE FUNCTION public.check_agent_ticket_transition()
    """)
    op.execute("""
        ALTER POLICY record_claim ON public.audit_log
        WITH CHECK (
            current_setting('app.role', true) = 'agent'
            AND actor_id = NULLIF(current_setting('app.user_id', true), '')::uuid
            AND EXISTS (
                SELECT 1 FROM public.tickets AS ticket
                WHERE ticket.id = audit_log.ticket_id AND ticket.assignee_id = audit_log.actor_id
                  AND (
                      (action = 'ticket_claimed' AND ticket.status = 'open')
                      OR (action = 'ticket_started' AND ticket.status = 'in_progress')
                  )
            )
        )
    """)


def downgrade() -> None:
    op.execute("""
        ALTER POLICY record_claim ON public.audit_log
        WITH CHECK (
            current_setting('app.role', true) = 'agent'
            AND actor_id = NULLIF(current_setting('app.user_id', true), '')::uuid
            AND action = 'ticket_claimed'
            AND EXISTS (
                SELECT 1 FROM public.tickets AS ticket
                WHERE ticket.id = audit_log.ticket_id AND ticket.assignee_id = audit_log.actor_id
            )
        )
    """)
    op.execute("DROP TRIGGER check_agent_ticket_transition ON public.tickets")
    op.execute("DROP FUNCTION public.check_agent_ticket_transition()")
    op.execute("DROP POLICY agent_start_work ON public.tickets")
    op.execute("REVOKE UPDATE (status) ON public.tickets FROM helpdesk_app")
