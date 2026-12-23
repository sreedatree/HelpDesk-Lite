-- Rollback-only, synthetic category and ticket routing checks.
\set ON_ERROR_STOP on
BEGIN;
DO $$
DECLARE
    ari constant uuid := '10000000-0000-4000-8000-000000000004';
    maya constant uuid := '10000000-0000-4000-8000-000000000001';
    jo constant uuid := '10000000-0000-4000-8000-000000000003';
    network constant uuid := '40000000-0000-4000-8000-000000000001';
    hardware constant uuid := '40000000-0000-4000-8000-000000000002';
    label text := 'Lab category ' || gen_random_uuid()::text;
    c record; changed record; temporary_team record;
    ticket_a uuid; ticket_b uuid;
BEGIN
    IF current_user <> 'helpdesk_app' OR current_database() <> 'helpdesk_lite' THEN
        RAISE EXCEPTION 'Run only as helpdesk_app in local helpdesk_lite';
    END IF;
    IF has_table_privilege(current_user,'public.categories','INSERT')
        OR has_column_privilege(current_user,'public.categories','team_id','UPDATE')
        OR has_table_privilege(current_user,'public.category_audit_log','SELECT')
        OR has_table_privilege(current_user,'public.category_audit_log','INSERT') THEN
        RAISE EXCEPTION 'Unexpected direct category privileges';
    END IF;
    PERFORM set_config('app.user_id',maya::text,true);
    PERFORM set_config('app.role','requester',true);
    BEGIN PERFORM public.list_admin_categories(1,''); RAISE EXCEPTION 'Requester directory allowed';
    EXCEPTION WHEN SQLSTATE 'P0231' THEN NULL; END;
    PERFORM set_config('app.role','admin',true);
    BEGIN PERFORM public.admin_save_category(NULL,NULL,label,hardware,true); RAISE EXCEPTION 'Forged admin allowed';
    EXCEPTION WHEN SQLSTATE 'P0231' THEN NULL; END;
    PERFORM set_config('app.user_id',ari::text,true);
    SELECT * INTO c FROM public.admin_save_category(NULL,NULL,label,hardware,true);
    IF c.version<>1 OR c.team_id<>hardware THEN RAISE EXCEPTION 'Create failed'; END IF;
    BEGIN PERFORM public.admin_save_category(NULL,NULL,upper(label),network,true); RAISE EXCEPTION 'Duplicate allowed';
    EXCEPTION WHEN unique_violation THEN NULL; END;
    PERFORM set_config('app.user_id',maya::text,true);
    PERFORM set_config('app.role','requester',true);
    INSERT INTO public.tickets(requester_id,category_id,team_id,request_id,title,description,impact)
        VALUES(maya,c.id,hardware,gen_random_uuid(),'Category lab before','Synthetic','minor') RETURNING id INTO ticket_a;
    PERFORM set_config('app.user_id',ari::text,true);
    PERFORM set_config('app.role','admin',true);
    SELECT * INTO changed FROM public.admin_save_category(c.id,c.version,label||' renamed',network,true);
    IF changed.version<>2 OR changed.team_id<>network THEN RAISE EXCEPTION 'Reroute failed'; END IF;
    BEGIN PERFORM public.admin_save_category(c.id,c.version,label,hardware,true); RAISE EXCEPTION 'Stale version allowed';
    EXCEPTION WHEN SQLSTATE 'P0252' THEN NULL; END;
    PERFORM public.admin_save_category(c.id,changed.version,changed.name,network,true);
    IF (SELECT count(*) FROM public.list_category_audit(c.id,1))<>2 THEN RAISE EXCEPTION 'No-op wrote audit'; END IF;
    IF NOT EXISTS(SELECT id FROM public.list_category_audit(c.id,1) WHERE action='updated'
                  AND actor_id=ari AND details->'from'->>'team_id'=hardware::text AND details->'to'->>'team_id'=network::text) THEN
        RAISE EXCEPTION 'Routing audit missing';
    END IF;
    PERFORM set_config('app.user_id',maya::text,true);
    PERFORM set_config('app.role','requester',true);
    INSERT INTO public.tickets(requester_id,category_id,team_id,request_id,title,description,impact)
        VALUES(maya,c.id,network,gen_random_uuid(),'Category lab after','Synthetic','minor') RETURNING id INTO ticket_b;
    IF NOT EXISTS(SELECT id FROM public.tickets WHERE id=ticket_a AND team_id=hardware AND version=1)
       OR NOT EXISTS(SELECT id FROM public.tickets WHERE id=ticket_b AND team_id=network) THEN
        RAISE EXCEPTION 'Existing routing changed or new routing incorrect';
    END IF;
    BEGIN
        INSERT INTO public.tickets(requester_id,category_id,team_id,request_id,title,description,impact)
            VALUES(maya,c.id,hardware,gen_random_uuid(),'Invalid stale routing','Synthetic','minor');
        RAISE EXCEPTION 'Old routing accepted for new ticket';
    EXCEPTION WHEN insufficient_privilege THEN NULL; END;
    PERFORM set_config('app.user_id',jo::text,true);
    PERFORM set_config('app.role','agent',true);
    BEGIN PERFORM public.list_category_audit(c.id,1); RAISE EXCEPTION 'Agent audit allowed';
    EXCEPTION WHEN SQLSTATE 'P0231' THEN NULL; END;
    PERFORM set_config('app.user_id',ari::text,true);
    PERFORM set_config('app.role','admin',true);
    SELECT * INTO temporary_team FROM public.admin_save_team(NULL,NULL,label||' team',true);
    SELECT * INTO changed FROM public.admin_save_category(c.id,changed.version,changed.name,temporary_team.id,true);
    BEGIN PERFORM public.admin_save_team(temporary_team.id,temporary_team.version,temporary_team.name,false);
        RAISE EXCEPTION 'Team deactivation allowed with active category';
    EXCEPTION WHEN SQLSTATE 'P0243' THEN NULL; END;
    SELECT * INTO changed FROM public.admin_save_category(c.id,changed.version,changed.name,temporary_team.id,false);
    PERFORM public.admin_save_team(temporary_team.id,temporary_team.version,temporary_team.name,false);
    IF EXISTS(SELECT id FROM public.list_category_routing_teams() WHERE id=temporary_team.id) THEN
        RAISE EXCEPTION 'Inactive routing choice exposed';
    END IF;
    BEGIN PERFORM public.admin_save_category(c.id,changed.version,changed.name,temporary_team.id,true);
        RAISE EXCEPTION 'Activation on inactive team allowed';
    EXCEPTION WHEN SQLSTATE 'P0253' THEN NULL; END;
    PERFORM set_config('app.user_id',maya::text,true);
    PERFORM set_config('app.role','requester',true);
    BEGIN
        INSERT INTO public.tickets(requester_id,category_id,team_id,request_id,title,description,impact)
            VALUES(maya,c.id,temporary_team.id,gen_random_uuid(),'Inactive route','Synthetic','minor');
        RAISE EXCEPTION 'Inactive category accepted';
    EXCEPTION WHEN insufficient_privilege THEN NULL; END;
    PERFORM set_config('app.user_id',ari::text,true);
    PERFORM set_config('app.role','admin',true);
    SELECT * INTO changed FROM public.admin_save_category(c.id,changed.version,changed.name,network,true);
    IF NOT changed.is_active OR (SELECT count(*) FROM public.list_category_audit(c.id,1))<>5 THEN
        RAISE EXCEPTION 'Reactivation or audit count incorrect';
    END IF;
    RAISE NOTICE 'Category administration, version, audit, routing and historical ticket checks passed; rolling back';
END;
$$;
ROLLBACK;
