"""Store public resolutions and allow assigned agents to close tickets."""

from alembic import op

revision = "0008_ticket_resolution"
down_revision = "0007_start_work"
branch_labels = None
depends_on = None


def define_transition(allow_close: bool) -> None:
    close_transition = """
        OR (OLD.status = 'in_progress' AND NEW.status = 'closed'
            AND OLD.assignee_id IS NOT NULL AND NEW.assignee_id = OLD.assignee_id)
    """ if allow_close else ""
    op.execute(f"""
        CREATE OR REPLACE FUNCTION public.check_agent_ticket_transition() RETURNS trigger
        LANGUAGE plpgsql SET search_path = pg_catalog AS $$
        BEGIN
            IF NEW.version = OLD.version + 1 AND (
                (OLD.status = 'open' AND (
                    (OLD.assignee_id IS NULL AND NEW.assignee_id IS NOT NULL AND NEW.status = 'open')
                    OR (OLD.assignee_id IS NOT NULL AND NEW.assignee_id = OLD.assignee_id
                        AND NEW.status = 'in_progress')
                ))
                {close_transition}
            ) THEN
                RETURN NEW;
            END IF;
            RAISE EXCEPTION 'Invalid agent ticket transition' USING ERRCODE = '23514';
        END;
        $$
    """)


def set_audit_policy(allow_close: bool) -> None:
    close_action = "OR (action = 'ticket_closed' AND ticket.status = 'closed')" if allow_close else ""
    op.execute(f"""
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
                      {close_action}
                  )
            )
        )
    """)


def upgrade() -> None:
    op.execute("""
        CREATE TABLE public.resolutions (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            ticket_id uuid NOT NULL REFERENCES public.tickets(id),
            cycle_no integer NOT NULL CHECK (cycle_no > 0),
            closed_by uuid NOT NULL REFERENCES public.users(id),
            assignee_id uuid REFERENCES public.users(id),
            team_id uuid NOT NULL REFERENCES public.teams(id),
            category_id uuid NOT NULL REFERENCES public.categories(id),
            cycle_started_at timestamptz NOT NULL,
            due_at timestamptz,
            closed_at timestamptz NOT NULL,
            public_summary text NOT NULL CHECK (char_length(btrim(public_summary)) BETWEEN 1 AND 5000),
            UNIQUE (ticket_id, cycle_no)
        )
    """)
    op.execute("ALTER TABLE public.resolutions ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.resolutions FORCE ROW LEVEL SECURITY")
    op.execute("GRANT SELECT ON public.resolutions TO helpdesk_app")
    op.execute("""
        GRANT INSERT (ticket_id, cycle_no, closed_by, assignee_id, team_id, category_id,
                      cycle_started_at, due_at, closed_at, public_summary)
        ON public.resolutions TO helpdesk_app
    """)
    op.execute("""
        CREATE POLICY resolution_read ON public.resolutions FOR SELECT TO helpdesk_app
        USING (EXISTS (SELECT 1 FROM public.tickets WHERE id = resolutions.ticket_id))
    """)
    op.execute("""
        CREATE POLICY resolution_insert ON public.resolutions FOR INSERT TO helpdesk_app
        WITH CHECK (
            current_setting('app.role', true) = 'agent'
            AND closed_by = NULLIF(current_setting('app.user_id', true), '')::uuid
            AND EXISTS (
                SELECT 1 FROM public.tickets AS ticket
                WHERE ticket.id = resolutions.ticket_id AND ticket.status = 'closed'
                  AND ticket.assignee_id = resolutions.closed_by
                  AND ticket.assignee_id = resolutions.assignee_id
                  AND ticket.cycle_no = resolutions.cycle_no
                  AND ticket.team_id = resolutions.team_id
                  AND ticket.category_id = resolutions.category_id
                  AND ticket.cycle_started_at = resolutions.cycle_started_at
                  AND ticket.due_at IS NOT DISTINCT FROM resolutions.due_at
                  AND ticket.closed_at = resolutions.closed_at
            )
        )
    """)
    op.execute("GRANT UPDATE (closed_at) ON public.tickets TO helpdesk_app")
    op.execute("""
        CREATE POLICY agent_close ON public.tickets FOR UPDATE TO helpdesk_app
        USING (
            current_setting('app.role', true) = 'agent'
            AND deleted_at IS NULL AND status = 'in_progress'
            AND assignee_id = NULLIF(current_setting('app.user_id', true), '')::uuid
            AND EXISTS (
                SELECT 1 FROM public.users AS account
                WHERE account.id = tickets.assignee_id AND account.role = 'agent' AND account.is_active
            )
        )
        WITH CHECK (
            current_setting('app.role', true) = 'agent'
            AND deleted_at IS NULL AND status = 'closed'
            AND assignee_id = NULLIF(current_setting('app.user_id', true), '')::uuid
        )
    """)
    define_transition(allow_close=True)
    set_audit_policy(allow_close=True)


def downgrade() -> None:
    set_audit_policy(allow_close=False)
    define_transition(allow_close=False)
    op.execute("DROP POLICY agent_close ON public.tickets")
    op.execute("REVOKE UPDATE (closed_at) ON public.tickets FROM helpdesk_app")
    op.drop_table("resolutions")
