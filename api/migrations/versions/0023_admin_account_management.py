"""Versioned admin account changes and separate account audit history."""
from alembic import op

revision = "0023_admin_account_management"
down_revision = "0022_admin_ticket_assignment"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE public.users ADD COLUMN account_version integer NOT NULL DEFAULT 1 CHECK (account_version > 0)")
    op.execute("""
        CREATE TABLE public.account_audit_log (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            actor_id uuid NOT NULL REFERENCES public.users(id),
            actor_name text NOT NULL,
            target_id uuid NOT NULL REFERENCES public.users(id),
            target_name text NOT NULL,
            changed_fields jsonb NOT NULL,
            occurred_at timestamptz NOT NULL DEFAULT statement_timestamp()
        )
    """)
    op.execute("CREATE INDEX ix_account_audit_target_recent ON public.account_audit_log (target_id, occurred_at DESC, id DESC)")
    op.execute("ALTER TABLE public.account_audit_log ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.account_audit_log FORCE ROW LEVEL SECURITY")
    op.execute("CREATE POLICY account_audit_owner ON public.account_audit_log TO CURRENT_USER USING (true) WITH CHECK (true)")
    op.execute("""
        CREATE FUNCTION public.require_account_admin() RETURNS uuid
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
        DECLARE actor uuid;
        BEGIN
            SELECT u.id INTO actor FROM public.users u
            WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::uuid
              AND current_setting('app.role', true) = 'admin' AND u.role = 'admin' AND u.is_active;
            IF NOT FOUND THEN RAISE EXCEPTION 'Active admin required' USING ERRCODE = 'P0231'; END IF;
            RETURN actor;
        END;
        $$
    """)
    op.execute("""
        CREATE FUNCTION public.list_admin_accounts(p_page integer, p_query text)
        RETURNS TABLE(id uuid, name text, role text, is_active boolean, version integer)
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
        BEGIN
            PERFORM public.require_account_admin();
            IF p_page IS NULL OR p_page < 1 OR p_query IS NULL OR length(p_query) > 120 THEN
                RAISE EXCEPTION 'Invalid page or search' USING ERRCODE = '22023';
            END IF;
            RETURN QUERY SELECT u.id, u.display_name, u.role, u.is_active, u.account_version
            FROM public.users u WHERE strpos(lower(u.display_name), lower(p_query)) > 0
            ORDER BY lower(u.display_name), u.id LIMIT 26 OFFSET (p_page::bigint - 1) * 25;
        END;
        $$
    """)
    op.execute("""
        CREATE FUNCTION public.admin_change_account(p_target uuid, p_version integer, p_role text, p_active boolean)
        RETURNS TABLE(id uuid, name text, role text, is_active boolean, version integer)
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
        DECLARE actor uuid; actor_label text; target public.users%ROWTYPE; changes jsonb := '{}'::jsonb;
        BEGIN
            IF p_target IS NULL OR p_version IS NULL OR p_version < 1 OR p_role IS NULL
                OR p_role NOT IN ('requester', 'agent', 'admin') OR p_active IS NULL THEN
                RAISE EXCEPTION 'Invalid account change' USING ERRCODE = '22023';
            END IF;
            PERFORM public.require_account_admin();
            -- Serialize all account changes; lock active admins as well so stale
            -- repeatable-read snapshots cannot remove the last admin concurrently.
            PERFORM pg_advisory_xact_lock(74622301);
            PERFORM u.id FROM public.users u WHERE u.role = 'admin' AND u.is_active ORDER BY u.id FOR UPDATE;
            actor := public.require_account_admin();
            SELECT u.display_name INTO actor_label FROM public.users u WHERE u.id = actor;
            SELECT u.* INTO target FROM public.users u WHERE u.id = p_target FOR UPDATE;
            IF NOT FOUND THEN RAISE EXCEPTION 'Account not found' USING ERRCODE = 'P0232'; END IF;
            IF target.account_version <> p_version THEN
                RAISE EXCEPTION 'Account changed' USING ERRCODE = 'P0233';
            END IF;
            IF target.role = 'admin' AND target.is_active AND (p_role <> 'admin' OR NOT p_active)
                AND NOT EXISTS (SELECT 1 FROM public.users u WHERE u.role = 'admin' AND u.is_active AND u.id <> p_target) THEN
                RAISE EXCEPTION 'Last active admin' USING ERRCODE = 'P0234';
            END IF;
            IF target.role IS DISTINCT FROM p_role THEN
                changes := changes || jsonb_build_object('role', jsonb_build_object('from', target.role, 'to', p_role));
            END IF;
            IF target.is_active IS DISTINCT FROM p_active THEN
                changes := changes || jsonb_build_object('is_active', jsonb_build_object('from', target.is_active, 'to', p_active));
            END IF;
            IF changes <> '{}'::jsonb THEN
                UPDATE public.users u SET role = p_role, is_active = p_active, account_version = u.account_version + 1
                WHERE u.id = p_target RETURNING u.* INTO target;
                INSERT INTO public.account_audit_log(actor_id, actor_name, target_id, target_name, changed_fields)
                VALUES (actor, actor_label, target.id, target.display_name, changes);
            END IF;
            RETURN QUERY SELECT target.id, target.display_name, target.role, target.is_active, target.account_version;
        END;
        $$
    """)
    op.execute("""
        CREATE FUNCTION public.list_account_audit(p_target uuid, p_page integer)
        RETURNS TABLE(id uuid, actor_id uuid, actor_name text, target_id uuid, target_name text,
                      changed_fields jsonb, occurred_at timestamptz)
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
        BEGIN
            PERFORM public.require_account_admin();
            IF p_page IS NULL OR p_page < 1 THEN RAISE EXCEPTION 'Invalid page' USING ERRCODE = '22023'; END IF;
            IF NOT EXISTS (SELECT 1 FROM public.users u WHERE u.id = p_target) THEN
                RAISE EXCEPTION 'Account not found' USING ERRCODE = 'P0232';
            END IF;
            RETURN QUERY SELECT a.id, a.actor_id, a.actor_name, a.target_id, a.target_name, a.changed_fields, a.occurred_at
            FROM public.account_audit_log a WHERE a.target_id = p_target
            ORDER BY a.occurred_at DESC, a.id DESC LIMIT 26 OFFSET (p_page::bigint - 1) * 25;
        END;
        $$
    """)
    for signature in ("require_account_admin()", "list_admin_accounts(integer, text)",
                      "admin_change_account(uuid, integer, text, boolean)", "list_account_audit(uuid, integer)"):
        op.execute(f"REVOKE EXECUTE ON FUNCTION public.{signature} FROM PUBLIC")
        if signature != "require_account_admin()":
            op.execute(f"GRANT EXECUTE ON FUNCTION public.{signature} TO helpdesk_app")


def downgrade() -> None:
    op.execute("DROP FUNCTION public.list_account_audit(uuid, integer)")
    op.execute("DROP FUNCTION public.admin_change_account(uuid, integer, text, boolean)")
    op.execute("DROP FUNCTION public.list_admin_accounts(integer, text)")
    op.execute("DROP FUNCTION public.require_account_admin()")
    op.execute("DROP TABLE public.account_audit_log")
    op.execute("ALTER TABLE public.users DROP COLUMN account_version")
