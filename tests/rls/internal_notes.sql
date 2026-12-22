-- Run as helpdesk_app against the migrated, seeded local database.
-- All fictional tickets, public replies and staff notes are rolled back.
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
    cross_team_ticket uuid;
    note_key uuid := gen_random_uuid();
    first_note record;
    replay record;
BEGIN
    IF current_user <> 'helpdesk_app' OR current_database() <> 'helpdesk_lite' THEN
        RAISE EXCEPTION 'Run only as helpdesk_app in local helpdesk_lite';
    END IF;
    IF has_table_privilege(current_user, 'public.ticket_internal_notes', 'INSERT,UPDATE,DELETE')
        OR has_column_privilege(current_user, 'public.ticket_internal_notes', 'body', 'INSERT')
        OR has_column_privilege(current_user, 'public.ticket_internal_notes', 'author_id', 'SELECT') THEN
        RAISE EXCEPTION 'Unexpected direct internal-note privileges';
    END IF;

    PERFORM set_config('app.user_id', maya::text, true);
    PERFORM set_config('app.role', 'requester', true);
    INSERT INTO public.tickets (requester_id, category_id, team_id, request_id, title, description, impact)
        VALUES (maya, 'd216d463-ffff-486f-ae39-9fd066021804', '40000000-0000-4000-8000-000000000002',
            gen_random_uuid(), 'Rollback note lab hardware', 'Fictional test', 'minor')
        RETURNING id INTO hardware_ticket;
    PERFORM public.add_public_ticket_comment(hardware_ticket, note_key, 'Public reply fixture');
    BEGIN
        PERFORM public.add_internal_ticket_note(hardware_ticket, note_key, 'Forbidden requester note');
        RAISE EXCEPTION 'Requester posted internal note to own ticket';
    EXCEPTION WHEN SQLSTATE 'P0193' THEN NULL;
    END;

    PERFORM set_config('app.user_id', leo::text, true);
    INSERT INTO public.tickets (requester_id, category_id, team_id, request_id, title, description, impact)
        VALUES (leo, 'd216d463-ffff-486f-ae39-9fd066021803', '40000000-0000-4000-8000-000000000001',
            gen_random_uuid(), 'Rollback note lab network', 'Fictional test', 'minor')
        RETURNING id INTO network_ticket;

    PERFORM set_config('app.user_id', jo::text, true);
    PERFORM set_config('app.role', 'agent', true);
    SELECT * INTO first_note FROM public.add_internal_ticket_note(hardware_ticket, note_key, 'Private marker note');
    SELECT * INTO replay FROM public.add_internal_ticket_note(hardware_ticket, note_key, 'Private marker note');
    IF NOT first_note.created OR replay.created OR first_note.id <> replay.id OR first_note.author_role <> 'agent' THEN
        RAISE EXCEPTION 'Note identity or retry handling failed';
    END IF;
    IF COALESCE(current_setting('app.comment_parent', true), '') <> '' THEN
        RAISE EXCEPTION 'Parent lock setting was not restored';
    END IF;
    BEGIN
        PERFORM public.add_internal_ticket_note(hardware_ticket, note_key, 'Changed text');
        RAISE EXCEPTION 'Reused key accepted changed body';
    EXCEPTION WHEN SQLSTATE 'P0192' THEN NULL;
    END;
    BEGIN
        PERFORM public.add_internal_ticket_note(network_ticket, gen_random_uuid(), 'Forbidden');
        RAISE EXCEPTION 'Jo posted outside ticket scope';
    EXCEPTION WHEN SQLSTATE 'P0191' THEN NULL;
    END;
    -- The cross-team assignment fixture may be closed or reassigned in local use.
    SELECT id INTO cross_team_ticket FROM public.tickets
    WHERE assignee_id = jo AND team_id = '40000000-0000-4000-8000-000000000001'
      AND status IN ('open', 'in_progress') LIMIT 1;
    IF cross_team_ticket IS NOT NULL THEN
        PERFORM public.add_internal_ticket_note(cross_team_ticket, gen_random_uuid(), 'Cross-team assigned fixture');
    ELSE
        RAISE NOTICE 'No working cross-team assignment; test that case when available';
    END IF;

    PERFORM set_config('app.user_id', ari::text, true);
    PERFORM set_config('app.role', 'admin', true);
    PERFORM public.add_internal_ticket_note(hardware_ticket, gen_random_uuid(), 'Ari note');
    PERFORM public.add_internal_ticket_note(network_ticket, gen_random_uuid(), 'Network admin note');
    IF (SELECT count(id) FROM public.ticket_internal_notes WHERE ticket_id IN (hardware_ticket, network_ticket)) <> 3 THEN
        RAISE EXCEPTION 'Admin note count incorrect';
    END IF;
    IF (SELECT count(id) FROM public.ticket_comments WHERE ticket_id = hardware_ticket) <> 1 THEN
        RAISE EXCEPTION 'Internal note contaminated public conversation';
    END IF;
    SELECT id INTO closed_ticket FROM public.tickets WHERE status = 'closed' LIMIT 1;
    IF closed_ticket IS NOT NULL THEN
        BEGIN
            PERFORM public.add_internal_ticket_note(closed_ticket, gen_random_uuid(), 'Forbidden');
            RAISE EXCEPTION 'Closed ticket accepted new note';
        EXCEPTION WHEN SQLSTATE 'P0194' THEN NULL;
        END;
    ELSE
        RAISE NOTICE 'No existing closed ticket; verify closed state in browser';
    END IF;

    PERFORM set_config('app.user_id', jo::text, true);
    PERFORM set_config('app.role', 'agent', true);
    IF (SELECT count(id) FROM public.ticket_internal_notes WHERE ticket_id = hardware_ticket) <> 2
        OR EXISTS (SELECT id FROM public.ticket_internal_notes WHERE ticket_id = network_ticket) THEN
        RAISE EXCEPTION 'Agent note read scope incorrect';
    END IF;

    PERFORM set_config('app.user_id', maya::text, true);
    PERFORM set_config('app.role', 'requester', true);
    IF EXISTS (SELECT id FROM public.ticket_internal_notes)
        OR (SELECT count(id) FROM public.ticket_comments WHERE ticket_id = hardware_ticket) <> 1 THEN
        RAISE EXCEPTION 'Requester saw internal notes or lost public reply';
    END IF;
    PERFORM set_config('app.role', 'admin', true);
    IF EXISTS (SELECT id FROM public.ticket_internal_notes) THEN
        RAISE EXCEPTION 'Forged role exposed notes';
    END IF;
    BEGIN
        PERFORM public.add_internal_ticket_note(hardware_ticket, gen_random_uuid(), 'Spoofed role');
        RAISE EXCEPTION 'Spoofed role posted note';
    EXCEPTION WHEN SQLSTATE 'P0193' THEN NULL;
    END;
    PERFORM set_config('app.user_id', '', true);
    PERFORM set_config('app.role', '', true);
    IF EXISTS (SELECT id FROM public.ticket_internal_notes) THEN
        RAISE EXCEPTION 'Missing identity exposed notes';
    END IF;
    BEGIN
        PERFORM public.add_internal_ticket_note(hardware_ticket, gen_random_uuid(), 'No identity');
        RAISE EXCEPTION 'Missing identity posted note';
    EXCEPTION WHEN SQLSTATE 'P0193' THEN NULL;
    END;
    RAISE NOTICE 'Internal note isolation, roles, retries and privileges passed; rolling back fixtures';
END;
$$;
ROLLBACK;
