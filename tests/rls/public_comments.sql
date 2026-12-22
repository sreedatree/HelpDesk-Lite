-- Run as helpdesk_app against the seeded local development database.
-- The fictional tickets and replies below are rolled back, even on failure.
\set ON_ERROR_STOP on
BEGIN;
DO $$
DECLARE
    maya constant uuid := '10000000-0000-4000-8000-000000000001';
    leo constant uuid := '10000000-0000-4000-8000-000000000002';
    jo constant uuid := '10000000-0000-4000-8000-000000000003';
    ari constant uuid := '10000000-0000-4000-8000-000000000004';
    hardware_ticket uuid;
    network_ticket uuid;
    closed_ticket uuid;
    reply_key uuid := gen_random_uuid();
    first_reply record;
    replay record;
BEGIN
    IF current_user <> 'helpdesk_app' OR current_database() <> 'helpdesk_lite' THEN
        RAISE EXCEPTION 'Run only as helpdesk_app in local helpdesk_lite';
    END IF;
    IF has_table_privilege(current_user, 'public.ticket_comments', 'INSERT,UPDATE,DELETE')
        OR has_column_privilege(current_user, 'public.ticket_comments', 'body', 'INSERT')
        OR has_column_privilege(current_user, 'public.ticket_comments', 'author_id', 'SELECT') THEN
        RAISE EXCEPTION 'Unexpected direct comment privileges';
    END IF;

    PERFORM set_config('app.user_id', maya::text, true);
    PERFORM set_config('app.role', 'requester', true);
    INSERT INTO public.tickets (requester_id, category_id, team_id, request_id, title, description, impact)
        VALUES (maya, 'd216d463-ffff-486f-ae39-9fd066021804', '40000000-0000-4000-8000-000000000002',
            gen_random_uuid(), 'Rollback reply lab hardware', 'Fictional test', 'minor')
        RETURNING id INTO hardware_ticket;
    SELECT * INTO first_reply FROM public.add_public_ticket_comment(hardware_ticket, reply_key, 'Maya reply');
    SELECT * INTO replay FROM public.add_public_ticket_comment(hardware_ticket, reply_key, 'Maya reply');
    IF NOT first_reply.created OR replay.created OR first_reply.id <> replay.id OR first_reply.author_role <> 'requester' THEN
        RAISE EXCEPTION 'Reply identity or retry handling failed';
    END IF;
    IF COALESCE(current_setting('app.comment_parent', true), '') <> '' THEN
        RAISE EXCEPTION 'Parent lock setting was not restored';
    END IF;
    BEGIN
        PERFORM public.add_public_ticket_comment(hardware_ticket, reply_key, 'Changed text');
        RAISE EXCEPTION 'Reused key accepted different body';
    EXCEPTION WHEN SQLSTATE 'P0192' THEN NULL;
    END;

    PERFORM set_config('app.user_id', leo::text, true);
    INSERT INTO public.tickets (requester_id, category_id, team_id, request_id, title, description, impact)
        VALUES (leo, 'd216d463-ffff-486f-ae39-9fd066021803', '40000000-0000-4000-8000-000000000001',
            gen_random_uuid(), 'Rollback reply lab network', 'Fictional test', 'minor')
        RETURNING id INTO network_ticket;
    PERFORM public.add_public_ticket_comment(network_ticket, gen_random_uuid(), 'Leo reply');
    IF EXISTS (SELECT id FROM public.ticket_comments WHERE ticket_id = hardware_ticket) THEN
        RAISE EXCEPTION 'Leo can read Maya replies';
    END IF;
    BEGIN
        PERFORM public.add_public_ticket_comment(hardware_ticket, gen_random_uuid(), 'Forbidden');
        RAISE EXCEPTION 'Leo posted to Maya ticket';
    EXCEPTION WHEN SQLSTATE 'P0191' THEN NULL;
    END;

    PERFORM set_config('app.user_id', jo::text, true);
    PERFORM set_config('app.role', 'agent', true);
    PERFORM public.add_public_ticket_comment(hardware_ticket, gen_random_uuid(), 'Jo reply');
    IF EXISTS (SELECT id FROM public.ticket_comments WHERE ticket_id = network_ticket) THEN
        RAISE EXCEPTION 'Jo read out-of-scope replies';
    END IF;
    BEGIN
        PERFORM public.add_public_ticket_comment(network_ticket, gen_random_uuid(), 'Forbidden');
        RAISE EXCEPTION 'Jo posted out of scope';
    EXCEPTION WHEN SQLSTATE 'P0191' THEN NULL;
    END;

    PERFORM set_config('app.user_id', ari::text, true);
    PERFORM set_config('app.role', 'admin', true);
    PERFORM public.add_public_ticket_comment(hardware_ticket, gen_random_uuid(), 'Ari reply');
    IF (SELECT count(id) FROM public.ticket_comments WHERE ticket_id IN (hardware_ticket, network_ticket)) <> 4 THEN
        RAISE EXCEPTION 'Admin reply count incorrect';
    END IF;
    SELECT id INTO closed_ticket FROM public.tickets WHERE status = 'closed' LIMIT 1;
    IF closed_ticket IS NOT NULL THEN
        BEGIN
            PERFORM public.add_public_ticket_comment(closed_ticket, gen_random_uuid(), 'Forbidden');
            RAISE EXCEPTION 'Closed ticket accepted new reply';
        EXCEPTION WHEN SQLSTATE 'P0194' THEN NULL;
        END;
    ELSE
        RAISE NOTICE 'No existing closed ticket; verify closed state in browser';
    END IF;

    PERFORM set_config('app.user_id', maya::text, true);
    PERFORM set_config('app.role', 'requester', true);
    IF (SELECT count(id) FROM public.ticket_comments WHERE ticket_id = hardware_ticket) <> 3 THEN
        RAISE EXCEPTION 'Requester cannot read authorized public conversation';
    END IF;
    PERFORM set_config('app.role', 'admin', true);
    IF EXISTS (SELECT id FROM public.ticket_comments) THEN
        RAISE EXCEPTION 'Forged role exposed replies';
    END IF;
    BEGIN
        PERFORM public.add_public_ticket_comment(hardware_ticket, gen_random_uuid(), 'Spoofed role');
        RAISE EXCEPTION 'Spoofed role posted reply';
    EXCEPTION WHEN SQLSTATE 'P0193' THEN NULL;
    END;
    PERFORM set_config('app.user_id', '', true);
    PERFORM set_config('app.role', '', true);
    IF EXISTS (SELECT id FROM public.ticket_comments) THEN
        RAISE EXCEPTION 'Missing identity exposed replies';
    END IF;
    RAISE NOTICE 'Public reply RLS, roles, retry and privilege checks passed; rolling back fixtures';
END;
$$;
ROLLBACK;
