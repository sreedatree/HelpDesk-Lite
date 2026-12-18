"""Record one escalation per overdue ticket cycle."""

from alembic import op

revision = "0014_deadline_escalations"
down_revision = "0013_scheduled_reminders"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE public.deadline_escalations (
            ticket_id uuid NOT NULL REFERENCES public.tickets(id),
            cycle_no integer NOT NULL CHECK (cycle_no > 0),
            due_at timestamptz NOT NULL,
            created_at timestamptz NOT NULL DEFAULT statement_timestamp(),
            PRIMARY KEY (ticket_id, cycle_no)
        )
    """)
    op.execute("ALTER TABLE public.deadline_escalations ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.deadline_escalations FORCE ROW LEVEL SECURITY")
    op.execute("GRANT SELECT ON public.deadline_escalations TO helpdesk_app")
    op.execute("""
        CREATE POLICY admin_escalation_read ON public.deadline_escalations
        FOR SELECT TO helpdesk_app
        USING (
            current_setting('app.role', true) = 'admin'
            AND EXISTS (
                SELECT 1 FROM public.users AS account
                WHERE account.id = NULLIF(current_setting('app.user_id', true), '')::uuid
                  AND account.is_active AND account.role = 'admin'
            )
        )
    """)
    op.execute("""
        CREATE POLICY escalation_ticket_read ON public.tickets
        FOR SELECT TO CURRENT_USER
        USING (
            current_setting('app.escalation_scan', true) = 'on'
            AND deleted_at IS NULL AND status IN ('open', 'in_progress')
            AND due_at <= statement_timestamp()
        )
    """)
    op.execute("""
        CREATE POLICY escalation_ticket_lock ON public.tickets
        FOR UPDATE TO CURRENT_USER
        USING (
            current_setting('app.escalation_scan', true) = 'on'
            AND deleted_at IS NULL AND status IN ('open', 'in_progress')
            AND due_at <= statement_timestamp()
        )
        WITH CHECK (false)
    """)
    op.execute("""
        CREATE POLICY scheduled_escalation_read ON public.deadline_escalations
        FOR SELECT TO CURRENT_USER
        USING (current_setting('app.escalation_scan', true) = 'on')
    """)
    op.execute("""
        CREATE POLICY scheduled_escalation_insert ON public.deadline_escalations
        FOR INSERT TO CURRENT_USER
        WITH CHECK (current_setting('app.escalation_scan', true) = 'on')
    """)
    op.execute("""
        CREATE FUNCTION public.run_scheduled_deadline_escalations() RETURNS bigint
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
        DECLARE
            previous_scan text := current_setting('app.escalation_scan', true);
            escalation_count bigint;
        BEGIN
            PERFORM set_config('app.escalation_scan', 'on', true);
            WITH eligible AS (
                SELECT ticket.id, ticket.cycle_no, ticket.due_at
                FROM public.tickets AS ticket
                WHERE ticket.status IN ('open', 'in_progress') AND ticket.deleted_at IS NULL
                  AND ticket.due_at <= statement_timestamp()
                  AND NOT EXISTS (
                      SELECT 1 FROM public.deadline_escalations AS escalation
                      WHERE escalation.ticket_id = ticket.id AND escalation.cycle_no = ticket.cycle_no
                  )
                ORDER BY ticket.due_at, ticket.id
                LIMIT 100
                FOR NO KEY UPDATE OF ticket SKIP LOCKED
            ), inserted AS (
                INSERT INTO public.deadline_escalations (ticket_id, cycle_no, due_at)
                SELECT id, cycle_no, due_at FROM eligible
                ON CONFLICT (ticket_id, cycle_no) DO NOTHING
                RETURNING 1
            )
            SELECT count(*) INTO escalation_count FROM inserted;
            PERFORM set_config('app.escalation_scan', COALESCE(previous_scan, ''), true);
            RETURN escalation_count;
        END;
        $$
    """)
    op.execute("REVOKE EXECUTE ON FUNCTION public.run_scheduled_deadline_escalations() FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION public.run_scheduled_deadline_escalations() TO helpdesk_app")


def downgrade() -> None:
    op.execute("DROP FUNCTION public.run_scheduled_deadline_escalations()")
    op.execute("DROP POLICY escalation_ticket_lock ON public.tickets")
    op.execute("DROP POLICY escalation_ticket_read ON public.tickets")
    op.drop_table("deadline_escalations", schema="public")
