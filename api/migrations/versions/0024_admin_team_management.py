"""Versioned team administration, membership changes and team audit."""
from alembic import op

revision = "0024_admin_team_management"
down_revision = "0023_admin_account_management"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE public.teams ADD COLUMN team_version integer NOT NULL DEFAULT 1 CHECK (team_version > 0)")
    op.execute("CREATE UNIQUE INDEX ix_teams_name_ci ON public.teams (lower(btrim(name)))")
    op.execute("CREATE POLICY admin_membership_owner ON public.team_members TO CURRENT_USER USING (true) WITH CHECK (true)")
    op.execute("""
        CREATE TABLE public.team_audit_log (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            team_id uuid NOT NULL REFERENCES public.teams(id),
            actor_id uuid NOT NULL REFERENCES public.users(id),
            actor_name text NOT NULL,
            action text NOT NULL CHECK (action IN ('created','updated','member_added','member_removed')),
            details jsonb NOT NULL,
            occurred_at timestamptz NOT NULL DEFAULT statement_timestamp()
        )
    """)
    op.execute("CREATE INDEX ix_team_audit_recent ON public.team_audit_log (team_id, occurred_at DESC, id DESC)")
    op.execute("ALTER TABLE public.team_audit_log ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.team_audit_log FORCE ROW LEVEL SECURITY")
    op.execute("CREATE POLICY team_audit_owner ON public.team_audit_log TO CURRENT_USER USING (true) WITH CHECK (true)")
    op.execute("""
        CREATE FUNCTION public.list_admin_teams(p_page integer,p_query text)
        RETURNS TABLE(id uuid,name text,is_active boolean,version integer)
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
        BEGIN
            PERFORM public.require_account_admin();
            IF p_page IS NULL OR p_page < 1 OR p_query IS NULL OR length(p_query)>120 THEN
                RAISE EXCEPTION 'Invalid search' USING ERRCODE='22023';
            END IF;
            RETURN QUERY SELECT t.id,t.name,t.is_active,t.team_version FROM public.teams t
            WHERE strpos(lower(t.name),lower(p_query)) > 0
            ORDER BY lower(t.name),t.id LIMIT 26 OFFSET (p_page::bigint-1)*25;
        END;
        $$
    """)
    op.execute("""
        CREATE FUNCTION public.list_admin_team_members(p_team uuid,p_page integer)
        RETURNS TABLE(id uuid,name text,role text,is_active boolean)
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
        BEGIN
            PERFORM public.require_account_admin();
            IF p_page IS NULL OR p_page < 1 THEN RAISE EXCEPTION 'Invalid page' USING ERRCODE='22023'; END IF;
            IF NOT EXISTS(SELECT 1 FROM public.teams t WHERE t.id=p_team) THEN
                RAISE EXCEPTION 'Team unavailable' USING ERRCODE='P0241';
            END IF;
            RETURN QUERY SELECT u.id,u.display_name,u.role,u.is_active
            FROM public.team_members m JOIN public.users u ON u.id=m.user_id WHERE m.team_id=p_team
            ORDER BY lower(u.display_name),u.id LIMIT 26 OFFSET (p_page::bigint-1)*25;
        END;
        $$
    """)
    op.execute("""
        CREATE FUNCTION public.list_team_audit(p_team uuid,p_page integer)
        RETURNS TABLE(id uuid,actor_id uuid,actor_name text,action text,details jsonb,occurred_at timestamptz)
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
        BEGIN
            PERFORM public.require_account_admin();
            IF p_page IS NULL OR p_page < 1 THEN RAISE EXCEPTION 'Invalid page' USING ERRCODE='22023'; END IF;
            IF NOT EXISTS(SELECT 1 FROM public.teams t WHERE t.id=p_team) THEN
                RAISE EXCEPTION 'Team unavailable' USING ERRCODE='P0241';
            END IF;
            RETURN QUERY SELECT a.id,a.actor_id,a.actor_name,a.action,a.details,a.occurred_at
            FROM public.team_audit_log a WHERE a.team_id=p_team
            ORDER BY a.occurred_at DESC,a.id DESC LIMIT 26 OFFSET (p_page::bigint-1)*25;
        END;
        $$
    """)
    op.execute("""
        CREATE FUNCTION public.admin_save_team(p_team uuid,p_version integer,p_name text,p_active boolean)
        RETURNS TABLE(id uuid,name text,is_active boolean,version integer)
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
        DECLARE actor uuid; label text; target public.teams%ROWTYPE; previous jsonb; event_action text;
        BEGIN
            PERFORM public.require_account_admin();
            -- Share the account-change lock so an actor cannot be demoted during an admin write.
            PERFORM pg_advisory_xact_lock(74622301);
            actor := public.require_account_admin();
            SELECT u.display_name INTO label FROM public.users u WHERE u.id=actor FOR UPDATE;
            IF p_name IS NULL OR length(btrim(p_name)) NOT BETWEEN 1 AND 120 OR p_name ~ '[[:cntrl:]]' OR p_active IS NULL
               OR (p_team IS NULL AND (p_version IS NOT NULL OR NOT p_active))
               OR (p_team IS NOT NULL AND (p_version IS NULL OR p_version < 1)) THEN
                RAISE EXCEPTION 'Invalid team change' USING ERRCODE='22023';
            END IF;
            p_name := btrim(p_name);
            IF p_team IS NULL THEN
                INSERT INTO public.teams(id,name,is_active) VALUES(gen_random_uuid(),p_name,true)
                RETURNING * INTO target;
                event_action := 'created';
                previous := NULL;
            ELSE
                SELECT t.* INTO target FROM public.teams t WHERE t.id=p_team FOR UPDATE;
                IF NOT FOUND THEN RAISE EXCEPTION 'Team unavailable' USING ERRCODE='P0241'; END IF;
                IF target.team_version<>p_version THEN RAISE EXCEPTION 'Stale team' USING ERRCODE='P0242'; END IF;
                IF target.name=p_name AND target.is_active=p_active THEN
                    RETURN QUERY SELECT target.id,target.name,target.is_active,target.team_version; RETURN;
                END IF;
                IF NOT p_active AND EXISTS(SELECT 1 FROM public.categories c WHERE c.team_id=p_team AND c.is_active) THEN
                    RAISE EXCEPTION 'Active categories route to this team' USING ERRCODE='P0243';
                END IF;
                previous := jsonb_build_object('name',target.name,'is_active',target.is_active);
                UPDATE public.teams t SET name=p_name,is_active=p_active,team_version=t.team_version+1
                WHERE t.id=p_team RETURNING t.* INTO target;
                event_action := 'updated';
            END IF;
            INSERT INTO public.team_audit_log(team_id,actor_id,actor_name,action,details)
            VALUES(target.id,actor,label,event_action,jsonb_build_object('from',previous,'to',
                jsonb_build_object('name',target.name,'is_active',target.is_active)));
            RETURN QUERY SELECT target.id,target.name,target.is_active,target.team_version;
        END;
        $$
    """)
    op.execute("""
        CREATE FUNCTION public.admin_change_team_member(p_team uuid,p_version integer,p_user uuid,p_member boolean)
        RETURNS TABLE(id uuid,name text,is_active boolean,version integer)
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
        DECLARE actor uuid; label text; target public.teams%ROWTYPE; member public.users%ROWTYPE; present boolean;
        BEGIN
            PERFORM public.require_account_admin();
            PERFORM pg_advisory_xact_lock(74622301);
            actor := public.require_account_admin();
            SELECT u.display_name INTO label FROM public.users u WHERE u.id=actor FOR UPDATE;
            IF p_team IS NULL OR p_version IS NULL OR p_version<1 OR p_user IS NULL OR p_member IS NULL THEN
                RAISE EXCEPTION 'Invalid membership' USING ERRCODE='22023';
            END IF;
            SELECT t.* INTO target FROM public.teams t WHERE t.id=p_team FOR UPDATE;
            IF NOT FOUND THEN RAISE EXCEPTION 'Team unavailable' USING ERRCODE='P0241'; END IF;
            IF target.team_version<>p_version THEN RAISE EXCEPTION 'Stale team' USING ERRCODE='P0242'; END IF;
            SELECT u.* INTO member FROM public.users u WHERE u.id=p_user FOR UPDATE;
            IF NOT FOUND THEN RAISE EXCEPTION 'Account unavailable' USING ERRCODE='P0244'; END IF;
            SELECT EXISTS(SELECT 1 FROM public.team_members m WHERE m.team_id=p_team AND m.user_id=p_user) INTO present;
            IF present IS DISTINCT FROM p_member THEN
                IF p_member THEN
                    IF NOT target.is_active OR member.role<>'agent' OR NOT member.is_active THEN
                        RAISE EXCEPTION 'Choose active agent and team' USING ERRCODE='P0244';
                    END IF;
                    INSERT INTO public.team_members(team_id,user_id) VALUES(p_team,p_user);
                ELSE
                    DELETE FROM public.team_members m WHERE m.team_id=p_team AND m.user_id=p_user;
                END IF;
                UPDATE public.teams t SET team_version=t.team_version+1 WHERE t.id=p_team RETURNING t.* INTO target;
                INSERT INTO public.team_audit_log(team_id,actor_id,actor_name,action,details)
                VALUES(p_team,actor,label,CASE WHEN p_member THEN 'member_added' ELSE 'member_removed' END,
                    jsonb_build_object('user_id',p_user,'name',member.display_name));
            END IF;
            RETURN QUERY SELECT target.id,target.name,target.is_active,target.team_version;
        END;
        $$
    """)
    for signature in signatures():
        op.execute(f"REVOKE EXECUTE ON FUNCTION public.{signature} FROM PUBLIC")
        op.execute(f"GRANT EXECUTE ON FUNCTION public.{signature} TO helpdesk_app")


def signatures():
    return ("list_admin_teams(integer,text)", "list_admin_team_members(uuid,integer)", "list_team_audit(uuid,integer)",
            "admin_save_team(uuid,integer,text,boolean)", "admin_change_team_member(uuid,integer,uuid,boolean)")


def downgrade() -> None:
    for signature in signatures():
        op.execute(f"DROP FUNCTION public.{signature}")
    op.execute("DROP TABLE public.team_audit_log")
    op.execute("DROP POLICY admin_membership_owner ON public.team_members")
    op.execute("DROP INDEX public.ix_teams_name_ci")
    op.execute("ALTER TABLE public.teams DROP COLUMN team_version")
