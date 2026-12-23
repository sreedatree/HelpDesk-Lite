"""Admin-controlled category configuration and independent audit."""
from alembic import op

revision = "0025_admin_category_management"
down_revision = "0024_admin_team_management"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE public.categories ADD COLUMN category_version integer NOT NULL DEFAULT 1 CHECK (category_version > 0)")
    op.execute("CREATE UNIQUE INDEX ix_categories_name_ci ON public.categories (lower(btrim(name)))")
    op.execute("""
        CREATE TABLE public.category_audit_log (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            category_id uuid NOT NULL REFERENCES public.categories(id),
            actor_id uuid NOT NULL REFERENCES public.users(id),
            actor_name text NOT NULL,
            action text NOT NULL CHECK (action IN ('created','updated')),
            details jsonb NOT NULL,
            occurred_at timestamptz NOT NULL DEFAULT statement_timestamp()
        )
    """)
    op.execute("CREATE INDEX ix_category_audit_recent ON public.category_audit_log (category_id, occurred_at DESC, id DESC)")
    op.execute("ALTER TABLE public.category_audit_log ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.category_audit_log FORCE ROW LEVEL SECURITY")
    op.execute("CREATE POLICY category_audit_owner ON public.category_audit_log TO CURRENT_USER USING (true) WITH CHECK (true)")
    op.execute("""
        CREATE FUNCTION public.list_admin_categories(p_page integer,p_query text)
        RETURNS TABLE(id uuid,name text,team_id uuid,team_name text,team_active boolean,is_active boolean,version integer)
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
        BEGIN
            PERFORM public.require_account_admin();
            IF p_page IS NULL OR p_page < 1 OR p_query IS NULL OR length(p_query)>120 THEN
                RAISE EXCEPTION 'Invalid search' USING ERRCODE='22023';
            END IF;
            RETURN QUERY SELECT c.id,c.name,c.team_id,t.name,t.is_active,c.is_active,c.category_version
            FROM public.categories c JOIN public.teams t ON t.id=c.team_id
            WHERE strpos(lower(c.name),lower(p_query)) > 0
            ORDER BY lower(c.name),c.id LIMIT 26 OFFSET (p_page::bigint-1)*25;
        END;
        $$
    """)
    op.execute("""
        CREATE FUNCTION public.list_category_routing_teams()
        RETURNS TABLE(id uuid,name text)
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
        BEGIN
            PERFORM public.require_account_admin();
            RETURN QUERY SELECT t.id,t.name FROM public.teams t WHERE t.is_active ORDER BY lower(t.name),t.id;
        END;
        $$
    """)
    op.execute("""
        CREATE FUNCTION public.list_category_audit(p_category uuid,p_page integer)
        RETURNS TABLE(id uuid,actor_id uuid,actor_name text,action text,details jsonb,occurred_at timestamptz)
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
        BEGIN
            PERFORM public.require_account_admin();
            IF p_page IS NULL OR p_page < 1 THEN RAISE EXCEPTION 'Invalid page' USING ERRCODE='22023'; END IF;
            IF NOT EXISTS(SELECT 1 FROM public.categories c WHERE c.id=p_category) THEN
                RAISE EXCEPTION 'Category unavailable' USING ERRCODE='P0251';
            END IF;
            RETURN QUERY SELECT a.id,a.actor_id,a.actor_name,a.action,a.details,a.occurred_at
            FROM public.category_audit_log a WHERE a.category_id=p_category
            ORDER BY a.occurred_at DESC,a.id DESC LIMIT 26 OFFSET (p_page::bigint-1)*25;
        END;
        $$
    """)
    op.execute("""
        CREATE FUNCTION public.admin_save_category(p_category uuid,p_version integer,p_name text,p_team uuid,p_active boolean)
        RETURNS TABLE(id uuid,name text,team_id uuid,team_name text,team_active boolean,is_active boolean,version integer)
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
        DECLARE actor uuid; label text; target public.categories%ROWTYPE; routing public.teams%ROWTYPE;
                previous jsonb; event_action text; previous_team_name text;
        BEGIN
            PERFORM public.require_account_admin();
            -- Same lock as team and account changes prevents concurrent routing/deactivation races.
            PERFORM pg_advisory_xact_lock(74622301);
            actor := public.require_account_admin();
            SELECT u.display_name INTO label FROM public.users u WHERE u.id=actor FOR UPDATE;
            IF p_name IS NULL OR length(btrim(p_name)) NOT BETWEEN 1 AND 120 OR p_name ~ '[[:cntrl:]]'
               OR p_team IS NULL OR p_active IS NULL
               OR (p_category IS NULL AND (p_version IS NOT NULL OR NOT p_active))
               OR (p_category IS NOT NULL AND (p_version IS NULL OR p_version<1)) THEN
                RAISE EXCEPTION 'Invalid category change' USING ERRCODE='22023';
            END IF;
            p_name := btrim(p_name);
            IF p_category IS NOT NULL THEN
                SELECT c.* INTO target FROM public.categories c WHERE c.id=p_category FOR UPDATE;
                IF NOT FOUND THEN RAISE EXCEPTION 'Category unavailable' USING ERRCODE='P0251'; END IF;
                IF target.category_version<>p_version THEN RAISE EXCEPTION 'Stale category' USING ERRCODE='P0252'; END IF;
                SELECT t.name INTO previous_team_name FROM public.teams t WHERE t.id=target.team_id;
            END IF;
            SELECT t.* INTO routing FROM public.teams t WHERE t.id=p_team FOR UPDATE;
            IF NOT FOUND OR (NOT routing.is_active AND (p_active OR p_category IS NULL OR target.team_id IS DISTINCT FROM p_team)) THEN
                RAISE EXCEPTION 'Choose an active routing team' USING ERRCODE='P0253';
            END IF;
            IF p_category IS NULL THEN
                INSERT INTO public.categories(id,name,team_id,is_active) VALUES(gen_random_uuid(),p_name,p_team,true)
                RETURNING * INTO target;
                event_action := 'created';
                previous := NULL;
            ELSE
                IF target.name=p_name AND target.team_id=p_team AND target.is_active=p_active THEN
                    RETURN QUERY SELECT target.id,target.name,target.team_id,routing.name,routing.is_active,target.is_active,target.category_version; RETURN;
                END IF;
                previous := jsonb_build_object('name',target.name,'team_id',target.team_id,'team_name',previous_team_name,'is_active',target.is_active);
                UPDATE public.categories c SET name=p_name,team_id=p_team,is_active=p_active,category_version=c.category_version+1
                WHERE c.id=p_category RETURNING c.* INTO target;
                event_action := 'updated';
            END IF;
            INSERT INTO public.category_audit_log(category_id,actor_id,actor_name,action,details)
            VALUES(target.id,actor,label,event_action,jsonb_build_object('from',previous,'to',
                jsonb_build_object('name',target.name,'team_id',target.team_id,'team_name',routing.name,'is_active',target.is_active)));
            RETURN QUERY SELECT target.id,target.name,target.team_id,routing.name,routing.is_active,target.is_active,target.category_version;
        END;
        $$
    """)
    for signature in signatures():
        op.execute(f"REVOKE EXECUTE ON FUNCTION public.{signature} FROM PUBLIC")
        op.execute(f"GRANT EXECUTE ON FUNCTION public.{signature} TO helpdesk_app")


def signatures():
    return ("list_admin_categories(integer,text)", "list_category_routing_teams()", "list_category_audit(uuid,integer)",
            "admin_save_category(uuid,integer,text,uuid,boolean)")


def downgrade() -> None:
    for signature in signatures():
        op.execute(f"DROP FUNCTION public.{signature}")
    op.execute("DROP TABLE public.category_audit_log")
    op.execute("DROP INDEX public.ix_categories_name_ci")
    op.execute("ALTER TABLE public.categories DROP COLUMN category_version")
