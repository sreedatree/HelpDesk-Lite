"""Admin-only reversible ticket archives, with immutable audit events."""
from alembic import op

revision = "0028_ticket_archive"
down_revision = "0027_first_admin_bootstrap"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE POLICY archive_owner_read ON public.tickets FOR SELECT TO CURRENT_USER
        USING (current_setting('app.role', true) = 'admin' AND (
            id = NULLIF(current_setting('app.archive_parent', true), '')::uuid
            OR (current_setting('app.archive_list', true) = 'yes' AND deleted_at IS NOT NULL)
        ))
    """)
    op.execute("""
        CREATE POLICY archive_owner_update ON public.tickets FOR UPDATE TO CURRENT_USER
        USING (current_setting('app.role', true) = 'admin'
            AND id = NULLIF(current_setting('app.archive_parent', true), '')::uuid)
        WITH CHECK (current_setting('app.role', true) = 'admin'
            AND id = NULLIF(current_setting('app.archive_parent', true), '')::uuid)
    """)
    op.execute("""
        CREATE POLICY archive_audit_insert ON public.audit_log FOR INSERT TO CURRENT_USER
        WITH CHECK (current_setting('app.role', true) = 'admin'
            AND actor_id = NULLIF(current_setting('app.user_id', true), '')::uuid
            AND ticket_id = NULLIF(current_setting('app.archive_parent', true), '')::uuid
            AND action IN ('ticket_archived', 'ticket_restored'))
    """)
    op.execute("""
        CREATE POLICY archive_audit_read ON public.audit_log FOR SELECT TO CURRENT_USER
        USING (current_setting('app.role', true) = 'admin'
            AND current_setting('app.archive_list', true) = 'yes'
            AND action = 'ticket_archived'
            AND EXISTS (SELECT 1 FROM public.tickets t WHERE t.id = audit_log.ticket_id
                        AND t.deleted_at IS NOT NULL))
    """)
    op.execute("""
        CREATE INDEX ix_tickets_archived_recent ON public.tickets (deleted_at DESC, id DESC)
        WHERE deleted_at IS NOT NULL
    """)
    op.execute("""
        CREATE FUNCTION public.list_archived_tickets(p_page integer)
        RETURNS TABLE(id uuid, title text, status text, version integer,
                      archived_at timestamptz, archived_by text)
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
        DECLARE previous_scope text := current_setting('app.archive_list', true);
        BEGIN
            PERFORM public.require_account_admin();
            IF p_page IS NULL OR p_page < 1 THEN
                RAISE EXCEPTION 'Invalid page' USING ERRCODE = '22023';
            END IF;
            PERFORM set_config('app.archive_list', 'yes', true);
            RETURN QUERY SELECT t.id, t.title, t.status, t.version, t.deleted_at,
                (SELECT a.actor_name FROM public.audit_log a
                 WHERE a.ticket_id = t.id AND a.action = 'ticket_archived'
                 ORDER BY a.occurred_at DESC, a.id DESC LIMIT 1)
            FROM public.tickets t WHERE t.deleted_at IS NOT NULL
            ORDER BY t.deleted_at DESC, t.id DESC LIMIT 26 OFFSET (p_page::bigint - 1) * 25;
            PERFORM set_config('app.archive_list', COALESCE(previous_scope, ''), true);
        END;
        $$
    """)
    op.execute("""
        CREATE FUNCTION public.admin_change_ticket_archive(p_ticket uuid, p_version integer, p_archive boolean)
        RETURNS uuid
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
        DECLARE actor uuid; parent public.tickets%ROWTYPE;
                archive_time timestamptz; previous_scope text := current_setting('app.archive_parent', true);
        BEGIN
            IF p_ticket IS NULL OR p_version IS NULL OR p_version < 1 OR p_archive IS NULL THEN
                RAISE EXCEPTION 'Invalid archive change' USING ERRCODE = '22023';
            END IF;
            SELECT u.id INTO actor FROM public.users u
                WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::uuid
                AND u.is_active AND u.role = 'admin' AND current_setting('app.role', true) = 'admin'
                FOR SHARE;
            IF NOT FOUND THEN RAISE EXCEPTION 'Active admin required' USING ERRCODE = 'P0231'; END IF;
            PERFORM set_config('app.archive_parent', p_ticket::text, true);
            SELECT t.* INTO parent FROM public.tickets t WHERE t.id = p_ticket FOR UPDATE;
            IF NOT FOUND THEN RAISE EXCEPTION 'Ticket unavailable' USING ERRCODE = 'P0281'; END IF;
            IF parent.version <> p_version OR (p_archive AND (parent.deleted_at IS NOT NULL OR parent.status <> 'closed'))
                OR (NOT p_archive AND parent.deleted_at IS NULL) THEN
                RAISE EXCEPTION 'Ticket changed or archive action is not allowed' USING ERRCODE = 'P0282';
            END IF;
            archive_time := CASE WHEN p_archive THEN statement_timestamp() ELSE NULL END;
            UPDATE public.tickets t SET deleted_at = archive_time,
                version = t.version + 1, updated_at = statement_timestamp()
                WHERE t.id = p_ticket AND t.version = p_version;
            IF NOT FOUND THEN RAISE EXCEPTION 'Ticket changed' USING ERRCODE = 'P0282'; END IF;
            INSERT INTO public.audit_log (actor_id, ticket_id, action, changed_fields)
                VALUES (actor, p_ticket, CASE WHEN p_archive THEN 'ticket_archived' ELSE 'ticket_restored' END,
                    jsonb_build_object('deleted_at', jsonb_build_object('from', parent.deleted_at, 'to', archive_time)));
            PERFORM set_config('app.archive_parent', COALESCE(previous_scope, ''), true);
            RETURN p_ticket;
        END;
        $$
    """)
    for signature in ("list_archived_tickets(integer)", "admin_change_ticket_archive(uuid, integer, boolean)"):
        op.execute(f"REVOKE ALL ON FUNCTION public.{signature} FROM PUBLIC")
        op.execute(f"GRANT EXECUTE ON FUNCTION public.{signature} TO helpdesk_app")


def downgrade() -> None:
    # Do not strand tickets in an archive that the previous API cannot restore.
    op.execute("ALTER TABLE public.tickets NO FORCE ROW LEVEL SECURITY")
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM public.tickets WHERE deleted_at IS NOT NULL) THEN
                RAISE EXCEPTION 'Restore archived tickets before downgrading';
            END IF;
        END $$
    """)
    op.execute("ALTER TABLE public.tickets FORCE ROW LEVEL SECURITY")
    op.execute("DROP FUNCTION public.admin_change_ticket_archive(uuid, integer, boolean)")
    op.execute("DROP FUNCTION public.list_archived_tickets(integer)")
    op.execute("DROP INDEX public.ix_tickets_archived_recent")
    op.execute("DROP POLICY archive_audit_read ON public.audit_log")
    op.execute("DROP POLICY archive_audit_insert ON public.audit_log")
    op.execute("DROP POLICY archive_owner_update ON public.tickets")
    op.execute("DROP POLICY archive_owner_read ON public.tickets")
