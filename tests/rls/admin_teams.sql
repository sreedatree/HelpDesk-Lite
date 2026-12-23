-- Rollback-only lab using fictional accounts and synthetic tickets.
\set ON_ERROR_STOP on
BEGIN;
DO $$
DECLARE
    ari constant uuid := '10000000-0000-4000-8000-000000000004';
    maya constant uuid := '10000000-0000-4000-8000-000000000001';
    jo constant uuid := '10000000-0000-4000-8000-000000000003';
    network constant uuid := '40000000-0000-4000-8000-000000000001';
    category constant uuid := 'd216d463-ffff-486f-ae39-9fd066021803';
    team record; changed record; new_team record;
    ticket_a uuid; ticket_b uuid; label text := 'Lab ' || gen_random_uuid()::text;
BEGIN
    IF current_user <> 'helpdesk_app' OR current_database() <> 'helpdesk_lite' THEN
        RAISE EXCEPTION 'Run only as helpdesk_app in local helpdesk_lite';
    END IF;
    IF has_table_privilege(current_user,'public.team_members','INSERT')
        OR has_table_privilege(current_user,'public.team_members','DELETE')
        OR has_column_privilege(current_user,'public.teams','name','UPDATE')
        OR has_table_privilege(current_user,'public.team_audit_log','SELECT') THEN
        RAISE EXCEPTION 'Unexpected direct admin privileges';
    END IF;
    PERFORM set_config('app.user_id',maya::text,true);
    PERFORM set_config('app.role','requester',true);
    BEGIN PERFORM public.list_admin_teams(1,''); RAISE EXCEPTION 'Requester directory allowed';
    EXCEPTION WHEN SQLSTATE 'P0231' THEN NULL; END;
    INSERT INTO public.tickets(requester_id,category_id,team_id,request_id,title,description,impact)
        VALUES(maya,category,network,gen_random_uuid(),'Team lab unassigned','Synthetic','minor') RETURNING id INTO ticket_a;
    INSERT INTO public.tickets(requester_id,category_id,team_id,request_id,title,description,impact)
        VALUES(maya,category,network,gen_random_uuid(),'Team lab assigned','Synthetic','minor') RETURNING id INTO ticket_b;
    PERFORM set_config('app.role','admin',true);
    BEGIN PERFORM public.admin_save_team(NULL,NULL,label,true); RAISE EXCEPTION 'Forged admin allowed';
    EXCEPTION WHEN SQLSTATE 'P0231' THEN NULL; END;
    PERFORM set_config('app.user_id',ari::text,true);
    SELECT * INTO team FROM public.list_admin_teams(1,'Network') WHERE id=network;
    IF team.id IS NULL OR NOT team.is_active OR EXISTS(SELECT id FROM public.list_admin_team_members(network,1) WHERE id=jo) THEN
        RAISE EXCEPTION 'Restore standard Network team and Jo Hardware membership before lab';
    END IF;
    BEGIN PERFORM public.admin_save_team(network,team.version,team.name,false); RAISE EXCEPTION 'Active category guard failed';
    EXCEPTION WHEN SQLSTATE 'P0243' THEN NULL; END;
    BEGIN PERFORM public.admin_change_team_member(network,team.version,maya,true); RAISE EXCEPTION 'Requester member accepted';
    EXCEPTION WHEN SQLSTATE 'P0244' THEN NULL; END;
    SELECT * INTO changed FROM public.admin_change_team_member(network,team.version,jo,true);
    IF changed.version<>team.version+1 THEN RAISE EXCEPTION 'Membership version failed'; END IF;
    BEGIN PERFORM public.admin_change_team_member(network,team.version,jo,false); RAISE EXCEPTION 'Stale membership accepted';
    EXCEPTION WHEN SQLSTATE 'P0242' THEN NULL; END;
    PERFORM public.admin_assign_ticket(ticket_b,1,jo);
    PERFORM set_config('app.user_id',jo::text,true);
    PERFORM set_config('app.role','agent',true);
    IF NOT EXISTS(SELECT id FROM public.tickets WHERE id=ticket_a) THEN RAISE EXCEPTION 'Added agent lacks access'; END IF;
    BEGIN PERFORM public.list_admin_team_members(network,1); RAISE EXCEPTION 'Agent roster allowed';
    EXCEPTION WHEN SQLSTATE 'P0231' THEN NULL; END;
    PERFORM set_config('app.user_id',ari::text,true);
    PERFORM set_config('app.role','admin',true);
    SELECT * INTO changed FROM public.admin_change_team_member(network,changed.version,jo,false);
    PERFORM set_config('app.user_id',jo::text,true);
    PERFORM set_config('app.role','agent',true);
    IF EXISTS(SELECT id FROM public.tickets WHERE id=ticket_a) OR NOT EXISTS(SELECT id FROM public.tickets WHERE id=ticket_b) THEN
        RAISE EXCEPTION 'Removal should revoke team scope but retain direct assignment';
    END IF;
    PERFORM set_config('app.user_id',ari::text,true);
    PERFORM set_config('app.role','admin',true);
    SELECT * INTO new_team FROM public.admin_save_team(NULL,NULL,label,true);
    BEGIN PERFORM public.admin_save_team(NULL,NULL,upper(label),true); RAISE EXCEPTION 'Duplicate name accepted';
    EXCEPTION WHEN unique_violation THEN NULL; END;
    SELECT * INTO changed FROM public.admin_change_team_member(new_team.id,new_team.version,jo,true);
    PERFORM public.admin_change_team_member(new_team.id,changed.version,jo,true);
    IF (SELECT count(*) FROM public.list_team_audit(new_team.id,1))<>2 THEN RAISE EXCEPTION 'No-op wrote audit'; END IF;
    SELECT * INTO changed FROM public.admin_save_team(new_team.id,changed.version,label||' renamed',false);
    IF changed.is_active OR changed.version<>3 THEN RAISE EXCEPTION 'Deactivate failed'; END IF;
    BEGIN PERFORM public.admin_change_team_member(new_team.id,changed.version,'10000000-0000-4000-8000-000000000005',true); RAISE EXCEPTION 'Inactive team addition allowed';
    EXCEPTION WHEN SQLSTATE 'P0244' THEN NULL; END;
    SELECT * INTO changed FROM public.admin_change_team_member(new_team.id,changed.version,jo,false);
    IF (SELECT count(*) FROM public.list_team_audit(new_team.id,1))<>4 THEN RAISE EXCEPTION 'Audit count incorrect'; END IF;
    IF NOT EXISTS(SELECT id FROM public.list_team_audit(new_team.id,1) WHERE action='member_removed' AND actor_id=ari AND details->>'user_id'=jo::text) THEN
        RAISE EXCEPTION 'Membership audit missing';
    END IF;
    RAISE NOTICE 'Team administration, audit, version, routing guard and ticket scope checks passed; rolling back';
END;
$$;
ROLLBACK;
