"""Persist one in-app deadline reminder per ticket cycle."""

from alembic import op

revision = "0012_deadline_reminders"
down_revision = "0011_ticket_priority"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE public.deadline_reminders (
            ticket_id uuid NOT NULL REFERENCES public.tickets(id),
            cycle_no integer NOT NULL CHECK (cycle_no > 0),
            recipient_id uuid NOT NULL REFERENCES public.users(id),
            due_at timestamptz NOT NULL,
            created_at timestamptz NOT NULL DEFAULT statement_timestamp(),
            PRIMARY KEY (ticket_id, cycle_no)
        )
    """)
    op.execute("CREATE INDEX ON public.deadline_reminders (recipient_id, created_at DESC)")
    op.execute("ALTER TABLE public.deadline_reminders ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.deadline_reminders FORCE ROW LEVEL SECURITY")
    op.execute("GRANT SELECT ON public.deadline_reminders TO helpdesk_app")
    op.execute("""
        GRANT INSERT (ticket_id, cycle_no, recipient_id, due_at)
        ON public.deadline_reminders TO helpdesk_app
    """)
    op.execute("""
        CREATE POLICY recipient_reminder_read ON public.deadline_reminders
        FOR SELECT TO helpdesk_app
        USING (
            current_setting('app.role', true) = 'agent'
            AND recipient_id = NULLIF(current_setting('app.user_id', true), '')::uuid
            AND EXISTS (
                SELECT 1 FROM public.tickets AS ticket
                WHERE ticket.id = deadline_reminders.ticket_id
            )
        )
    """)
    op.execute("""
        CREATE POLICY assigned_agent_reminder_insert ON public.deadline_reminders
        FOR INSERT TO helpdesk_app
        WITH CHECK (
            current_setting('app.role', true) = 'agent'
            AND recipient_id = NULLIF(current_setting('app.user_id', true), '')::uuid
            AND EXISTS (
                SELECT 1 FROM public.users AS account
                WHERE account.id = deadline_reminders.recipient_id AND account.is_active
                  AND account.role = 'agent'
            )
            AND EXISTS (
                SELECT 1 FROM public.tickets AS ticket
                WHERE ticket.id = deadline_reminders.ticket_id
                  AND ticket.cycle_no = deadline_reminders.cycle_no
                  AND ticket.assignee_id = deadline_reminders.recipient_id
                  AND ticket.status IN ('open', 'in_progress') AND ticket.deleted_at IS NULL
                  AND ticket.due_at = deadline_reminders.due_at
                  AND statement_timestamp() >= ticket.sla_started_at
                      + (ticket.due_at - ticket.sla_started_at) * 0.75
                  AND statement_timestamp() < ticket.due_at
            )
        )
    """)


def downgrade() -> None:
    op.drop_table("deadline_reminders", schema="public")
