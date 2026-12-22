"""Expose a narrow, role-scoped operation for the reminder worker."""

from alembic import op

revision = "0013_scheduled_reminders"
down_revision = "0012_deadline_reminders"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # The function runs as the migration owner. FORCE RLS still applies to
    # tickets and reminders, so its policies are scoped to this function's role.
    op.execute("""
        CREATE POLICY scheduled_ticket_read ON public.tickets
        FOR SELECT TO CURRENT_USER
        USING (
            current_setting('app.deadline_scan', true) = 'on'
            AND assignee_id IS NOT NULL AND deleted_at IS NULL
            AND status IN ('open', 'in_progress')
        )
    """)
    op.execute("""
        CREATE POLICY scheduled_ticket_lock ON public.tickets
        FOR UPDATE TO CURRENT_USER
        USING (
            current_setting('app.deadline_scan', true) = 'on'
            AND assignee_id IS NOT NULL AND deleted_at IS NULL
            AND status IN ('open', 'in_progress')
        )
        WITH CHECK (false)
    """)
    op.execute("""
        CREATE POLICY scheduled_reminder_read ON public.deadline_reminders
        FOR SELECT TO CURRENT_USER
        USING (current_setting('app.deadline_scan', true) = 'on')
    """)
    op.execute("""
        CREATE POLICY scheduled_reminder_insert ON public.deadline_reminders
        FOR INSERT TO CURRENT_USER
        WITH CHECK (current_setting('app.deadline_scan', true) = 'on')
    """)
    op.execute("""
        CREATE FUNCTION public.run_scheduled_deadline_reminders() RETURNS bigint
        LANGUAGE plpgsql SECURITY DEFINER
        SET search_path = pg_catalog
        AS $$
        DECLARE
            previous_scan text := current_setting('app.deadline_scan', true);
            reminder_count bigint;
        BEGIN
            PERFORM set_config('app.deadline_scan', 'on', true);
            WITH eligible AS (
                SELECT ticket.id, ticket.cycle_no, ticket.assignee_id, ticket.due_at
                FROM public.tickets AS ticket
                JOIN public.users AS assignee ON assignee.id = ticket.assignee_id
                WHERE assignee.is_active AND assignee.role = 'agent'
                  AND ticket.status IN ('open', 'in_progress') AND ticket.deleted_at IS NULL
                  AND statement_timestamp() >= ticket.sla_started_at
                      + (ticket.due_at - ticket.sla_started_at) * 0.75
                  AND statement_timestamp() < ticket.due_at
                  AND NOT EXISTS (
                      SELECT 1 FROM public.deadline_reminders AS reminder
                      WHERE reminder.ticket_id = ticket.id AND reminder.cycle_no = ticket.cycle_no
                  )
                ORDER BY ticket.due_at, ticket.id
                LIMIT 100
                FOR NO KEY UPDATE OF ticket SKIP LOCKED
            ), inserted AS (
                INSERT INTO public.deadline_reminders (ticket_id, cycle_no, recipient_id, due_at)
                SELECT id, cycle_no, assignee_id, due_at FROM eligible
                ON CONFLICT (ticket_id, cycle_no) DO NOTHING
                RETURNING 1
            )
            SELECT count(*) INTO reminder_count FROM inserted;
            PERFORM set_config('app.deadline_scan', COALESCE(previous_scan, ''), true);
            RETURN reminder_count;
        END;
        $$
    """)
    op.execute("REVOKE EXECUTE ON FUNCTION public.run_scheduled_deadline_reminders() FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION public.run_scheduled_deadline_reminders() TO helpdesk_app")


def downgrade() -> None:
    op.execute("DROP FUNCTION public.run_scheduled_deadline_reminders()")
    op.execute("DROP POLICY scheduled_reminder_insert ON public.deadline_reminders")
    op.execute("DROP POLICY scheduled_reminder_read ON public.deadline_reminders")
    op.execute("DROP POLICY scheduled_ticket_lock ON public.tickets")
    op.execute("DROP POLICY scheduled_ticket_read ON public.tickets")
