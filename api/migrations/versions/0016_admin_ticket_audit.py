"""Allow admins to read ticket audit events and preserve actor names."""

from alembic import op

revision = "0016_admin_ticket_audit"
down_revision = "0015_public_ticket_history"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE public.audit_log ADD COLUMN actor_name text")
    op.execute("ALTER TABLE public.audit_log NO FORCE ROW LEVEL SECURITY")
    op.execute("""
        UPDATE public.audit_log AS event
        SET actor_name = COALESCE(NULLIF(btrim(actor.display_name), ''), 'Unknown user')
        FROM public.users AS actor
        WHERE actor.id = event.actor_id
    """)
    op.execute("ALTER TABLE public.audit_log ALTER COLUMN actor_name SET NOT NULL")
    op.execute("ALTER TABLE public.audit_log FORCE ROW LEVEL SECURITY")
    op.execute("CREATE INDEX ix_audit_log_ticket_recent ON public.audit_log (ticket_id, occurred_at DESC, id DESC)")
    op.execute("""
        CREATE FUNCTION public.capture_audit_actor_name() RETURNS trigger
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
        BEGIN
            SELECT COALESCE(NULLIF(btrim(display_name), ''), 'Unknown user')
            INTO NEW.actor_name FROM public.users WHERE id = NEW.actor_id;
            RETURN NEW;
        END;
        $$
    """)
    op.execute("REVOKE EXECUTE ON FUNCTION public.capture_audit_actor_name() FROM PUBLIC")
    op.execute("""
        CREATE TRIGGER capture_audit_actor_name BEFORE INSERT ON public.audit_log
        FOR EACH ROW EXECUTE FUNCTION public.capture_audit_actor_name()
    """)
    op.execute("GRANT SELECT ON public.audit_log TO helpdesk_app")
    op.execute("""
        CREATE POLICY admin_ticket_audit_read ON public.audit_log
        FOR SELECT TO helpdesk_app
        USING (
            current_setting('app.role', true) = 'admin'
            AND EXISTS (
                SELECT 1 FROM public.users AS admin
                WHERE admin.id = NULLIF(current_setting('app.user_id', true), '')::uuid
                  AND admin.role = 'admin' AND admin.is_active
            )
            AND EXISTS (
                SELECT 1 FROM public.tickets AS ticket WHERE ticket.id = audit_log.ticket_id
            )
        )
    """)


def downgrade() -> None:
    op.execute("DROP POLICY admin_ticket_audit_read ON public.audit_log")
    op.execute("REVOKE SELECT ON public.audit_log FROM helpdesk_app")
    op.execute("DROP TRIGGER capture_audit_actor_name ON public.audit_log")
    op.execute("DROP FUNCTION public.capture_audit_actor_name()")
    op.execute("DROP INDEX public.ix_audit_log_ticket_recent")
    op.execute("ALTER TABLE public.audit_log DROP COLUMN actor_name")
