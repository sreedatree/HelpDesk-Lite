"""Publish resolution and reopening events without exposing the audit log."""

from alembic import op

revision = "0015_public_ticket_history"
down_revision = "0014_deadline_escalations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE public.ticket_history_events (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            ticket_id uuid NOT NULL REFERENCES public.tickets(id),
            kind text NOT NULL CHECK (kind IN ('resolved', 'reopened')),
            actor_name text NOT NULL,
            occurred_at timestamptz NOT NULL,
            resolution_id uuid UNIQUE REFERENCES public.resolutions(id),
            CHECK ((kind = 'resolved') = (resolution_id IS NOT NULL))
        )
    """)
    op.execute("""
        CREATE INDEX ON public.ticket_history_events (ticket_id, occurred_at DESC, id)
    """)
    # Backfill within the migration transaction as the table owner. FORCE is
    # restored before commit, and the application role remains subject to RLS.
    op.execute("ALTER TABLE public.resolutions NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.audit_log NO FORCE ROW LEVEL SECURITY")
    op.execute("""
        INSERT INTO public.ticket_history_events (ticket_id, kind, actor_name, occurred_at, resolution_id)
        SELECT r.ticket_id, 'resolved', COALESCE(NULLIF(btrim(u.display_name), ''), 'Support agent'),
               r.closed_at, r.id
        FROM public.resolutions AS r
        JOIN public.users AS u ON u.id = r.closed_by
    """)
    op.execute("""
        INSERT INTO public.ticket_history_events (ticket_id, kind, actor_name, occurred_at)
        SELECT a.ticket_id, 'reopened', COALESCE(NULLIF(btrim(u.display_name), ''), 'Requester'),
               a.occurred_at
        FROM public.audit_log AS a
        JOIN public.users AS u ON u.id = a.actor_id
        WHERE a.action = 'ticket_reopened'
    """)
    op.execute("ALTER TABLE public.audit_log FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.resolutions FORCE ROW LEVEL SECURITY")

    op.execute("ALTER TABLE public.ticket_history_events ENABLE ROW LEVEL SECURITY")
    # The owner writes via the trigger; the non-owner app role can only read.
    op.execute("GRANT SELECT ON public.ticket_history_events TO helpdesk_app")
    op.execute("""
        CREATE POLICY public_history_read ON public.ticket_history_events
        FOR SELECT TO helpdesk_app
        USING (EXISTS (
            SELECT 1 FROM public.tickets AS ticket WHERE ticket.id = ticket_history_events.ticket_id
        ))
    """)
    op.execute("""
        CREATE FUNCTION public.publish_ticket_history() RETURNS trigger
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
        DECLARE
            display text;
        BEGIN
            IF TG_TABLE_NAME = 'resolutions' THEN
                SELECT NULLIF(btrim(display_name), '') INTO display
                FROM public.users WHERE id = NEW.closed_by;
                INSERT INTO public.ticket_history_events
                    (ticket_id, kind, actor_name, occurred_at, resolution_id)
                VALUES (NEW.ticket_id, 'resolved', COALESCE(display, 'Support agent'), NEW.closed_at, NEW.id);
            ELSE
                SELECT NULLIF(btrim(display_name), '') INTO display
                FROM public.users WHERE id = NEW.actor_id;
                INSERT INTO public.ticket_history_events
                    (ticket_id, kind, actor_name, occurred_at)
                VALUES (NEW.ticket_id, 'reopened', COALESCE(display, 'Requester'), NEW.occurred_at);
            END IF;
            RETURN NEW;
        END;
        $$
    """)
    op.execute("REVOKE EXECUTE ON FUNCTION public.publish_ticket_history() FROM PUBLIC")
    op.execute("""
        CREATE TRIGGER publish_public_resolution AFTER INSERT ON public.resolutions
        FOR EACH ROW EXECUTE FUNCTION public.publish_ticket_history()
    """)
    op.execute("""
        CREATE TRIGGER publish_public_reopening AFTER INSERT ON public.audit_log
        FOR EACH ROW WHEN (NEW.action = 'ticket_reopened')
        EXECUTE FUNCTION public.publish_ticket_history()
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER publish_public_reopening ON public.audit_log")
    op.execute("DROP TRIGGER publish_public_resolution ON public.resolutions")
    op.execute("DROP FUNCTION public.publish_ticket_history()")
    op.drop_table("ticket_history_events", schema="public")
