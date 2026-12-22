-- Run as helpdesk_app in local helpdesk_lite. Metadata-only synthetic fixtures.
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
    retry_key uuid := gen_random_uuid();
    digest text := repeat('a', 64);
    first_file record;
    retry_file record;
BEGIN
    IF current_user <> 'helpdesk_app' OR current_database() <> 'helpdesk_lite' THEN
        RAISE EXCEPTION 'Run only as helpdesk_app in local helpdesk_lite';
    END IF;
    IF has_table_privilege(current_user, 'public.ticket_attachments', 'INSERT,UPDATE,DELETE')
       OR has_column_privilege(current_user, 'public.ticket_attachments', 'uploaded_by', 'SELECT')
       OR has_column_privilege(current_user, 'public.ticket_attachments', 'file_name', 'INSERT') THEN
        RAISE EXCEPTION 'Unexpected direct attachment privileges';
    END IF;
    PERFORM set_config('app.user_id', maya::text, true);
    PERFORM set_config('app.role', 'requester', true);
    INSERT INTO public.tickets (requester_id, category_id, team_id, request_id, title, description, impact)
        VALUES (maya, 'd216d463-ffff-486f-ae39-9fd066021804', '40000000-0000-4000-8000-000000000002',
                gen_random_uuid(), 'Rollback attachment lab', 'Synthetic', 'minor')
        RETURNING id INTO hardware_ticket;
    SELECT * INTO first_file FROM public.add_ticket_attachment(hardware_ticket, retry_key, 'test.png', 'image/png', 100, digest);
    SELECT * INTO retry_file FROM public.add_ticket_attachment(hardware_ticket, retry_key, 'test.png', 'image/png', 100, digest);
    IF NOT first_file.created OR retry_file.created OR first_file.id <> retry_file.id OR first_file.uploader_name <> 'Maya' THEN
        RAISE EXCEPTION 'Attachment retry or identity failed';
    END IF;
    BEGIN
        PERFORM public.add_ticket_attachment(hardware_ticket, retry_key, 'changed.png', 'image/png', 100, digest);
        RAISE EXCEPTION 'Changed file was accepted';
    EXCEPTION WHEN SQLSTATE 'P0192' THEN NULL;
    END;
    BEGIN
        PERFORM public.add_ticket_attachment(hardware_ticket, gen_random_uuid(), '../test.png', 'image/png', 100, digest);
        RAISE EXCEPTION 'Path traversal name was accepted';
    EXCEPTION WHEN SQLSTATE '22023' THEN NULL;
    END;

    PERFORM set_config('app.user_id', leo::text, true);
    INSERT INTO public.tickets (requester_id, category_id, team_id, request_id, title, description, impact)
        VALUES (leo, 'd216d463-ffff-486f-ae39-9fd066021803', '40000000-0000-4000-8000-000000000001',
                gen_random_uuid(), 'Rollback attachment lab network', 'Synthetic', 'minor')
        RETURNING id INTO network_ticket;
    PERFORM public.add_ticket_attachment(network_ticket, gen_random_uuid(), 'leo.pdf', 'application/pdf', 100, digest);
    IF EXISTS (SELECT id FROM public.ticket_attachments WHERE id = first_file.id) THEN
        RAISE EXCEPTION 'Leo can see Maya attachment metadata';
    END IF;
    BEGIN
        PERFORM public.add_ticket_attachment(hardware_ticket, gen_random_uuid(), 'test.png', 'image/png', 100, digest);
        RAISE EXCEPTION 'Leo uploaded to Maya ticket';
    EXCEPTION WHEN SQLSTATE 'P0191' THEN NULL;
    END;

    PERFORM set_config('app.user_id', jo::text, true);
    PERFORM set_config('app.role', 'agent', true);
    PERFORM public.add_ticket_attachment(hardware_ticket, gen_random_uuid(), 'jo.jpg', 'image/jpeg', 100, digest);
    IF NOT EXISTS (SELECT id FROM public.ticket_attachments WHERE id = first_file.id)
       OR EXISTS (SELECT id FROM public.ticket_attachments WHERE ticket_id = network_ticket) THEN
        RAISE EXCEPTION 'Agent scope failed';
    END IF;
    BEGIN
        PERFORM public.add_ticket_attachment(network_ticket, gen_random_uuid(), 'test.png', 'image/png', 100, digest);
        RAISE EXCEPTION 'Agent uploaded outside scope';
    EXCEPTION WHEN SQLSTATE 'P0191' THEN NULL;
    END;
    PERFORM set_config('app.user_id', ari::text, true);
    PERFORM set_config('app.role', 'admin', true);
    PERFORM public.add_ticket_attachment(hardware_ticket, gen_random_uuid(), 'ari.pdf', 'application/pdf', 100, digest);
    IF (SELECT count(id) FROM public.ticket_attachments WHERE ticket_id IN (hardware_ticket, network_ticket)) <> 4 THEN
        RAISE EXCEPTION 'Admin scope failed';
    END IF;
    SELECT id INTO closed_ticket FROM public.tickets WHERE status = 'closed' LIMIT 1;
    IF closed_ticket IS NOT NULL THEN
        BEGIN
            PERFORM public.add_ticket_attachment(closed_ticket, gen_random_uuid(), 'test.png', 'image/png', 100, digest);
            RAISE EXCEPTION 'Closed ticket accepted upload';
        EXCEPTION WHEN SQLSTATE 'P0194' THEN NULL;
        END;
    ELSE
        RAISE NOTICE 'No closed ticket; verify closed-state upload rejection in browser';
    END IF;
    PERFORM set_config('app.user_id', maya::text, true);
    PERFORM set_config('app.role', 'admin', true);
    IF EXISTS (SELECT id FROM public.ticket_attachments) THEN RAISE EXCEPTION 'Forged role exposed data'; END IF;
    BEGIN
        PERFORM public.add_ticket_attachment(hardware_ticket, gen_random_uuid(), 'test.png', 'image/png', 100, digest);
        RAISE EXCEPTION 'Forged role accepted';
    EXCEPTION WHEN SQLSTATE 'P0193' THEN NULL;
    END;
    PERFORM set_config('app.user_id', '', true);
    PERFORM set_config('app.role', '', true);
    IF EXISTS (SELECT id FROM public.ticket_attachments) THEN RAISE EXCEPTION 'Missing identity exposed data'; END IF;
    RAISE NOTICE 'Attachment RLS, retry and privilege checks passed; rolling back fixtures';
END;
$$;
ROLLBACK;
