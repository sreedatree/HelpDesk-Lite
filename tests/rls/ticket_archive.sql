-- Run only as helpdesk_app in the seeded demo database; all changes roll back.
\set ON_ERROR_STOP on
BEGIN;
DO $$
DECLARE
    maya constant uuid := '10000000-0000-4000-8000-000000000001';
    jo constant uuid := '10000000-0000-4000-8000-000000000003';
    ari constant uuid := '10000000-0000-4000-8000-000000000004';
    ticket_id_var uuid;
    before_ticket public.tickets%ROWTYPE;
    after_ticket public.tickets%ROWTYPE;
BEGIN
    IF current_user <> 'helpdesk_app' OR current_database() <> 'helpdesk_lite' THEN
        RAISE EXCEPTION 'Run only as helpdesk_app in local helpdesk_lite';
    END IF;
    PERFORM set_config('app.user_id', maya::text, true);
    PERFORM set_config('app.role', 'requester', true);
    INSERT INTO public.tickets (requester_id, category_id, team_id, request_id, title, description, impact)
    VALUES (maya, 'd216d463-ffff-486f-ae39-9fd066021803', '40000000-0000-4000-8000-000000000001',
            gen_random_uuid(), 'Rollback archive lab', 'Synthetic example', 'minor')
    RETURNING id INTO ticket_id_var;
    BEGIN
        PERFORM public.list_archived_tickets(1);
        RAISE EXCEPTION 'Requester listed archive';
    EXCEPTION WHEN SQLSTATE 'P0231' THEN NULL;
    END;
    BEGIN
        PERFORM public.admin_change_ticket_archive(ticket_id_var, 1, true);
        RAISE EXCEPTION 'Requester archived ticket';
    EXCEPTION WHEN SQLSTATE 'P0231' THEN NULL;
    END;
    PERFORM set_config('app.role', 'admin', true);
    BEGIN
        PERFORM public.list_archived_tickets(1);
        RAISE EXCEPTION 'Forged admin role succeeded';
    EXCEPTION WHEN SQLSTATE 'P0231' THEN NULL;
    END;
    PERFORM set_config('app.user_id', ari::text, true);
    BEGIN
        PERFORM public.admin_change_ticket_archive(ticket_id_var, 1, true);
        RAISE EXCEPTION 'Open ticket archived';
    EXCEPTION WHEN SQLSTATE 'P0282' THEN NULL;
    END;
    PERFORM public.admin_assign_ticket(ticket_id_var, 1, jo);
    PERFORM set_config('app.user_id', jo::text, true);
    PERFORM set_config('app.role', 'agent', true);
    UPDATE public.tickets SET priority = 'high', version = version + 1, updated_at = now() WHERE id = ticket_id_var;
    UPDATE public.tickets SET status = 'in_progress', version = version + 1, updated_at = now() WHERE id = ticket_id_var;
    UPDATE public.tickets SET status = 'closed', closed_at = now(), version = version + 1, updated_at = now() WHERE id = ticket_id_var;
    IF NOT FOUND THEN RAISE EXCEPTION 'Could not close fixture'; END IF;
    PERFORM set_config('app.user_id', ari::text, true);
    PERFORM set_config('app.role', 'admin', true);
    SELECT * INTO before_ticket FROM public.tickets WHERE id = ticket_id_var;
    BEGIN
        PERFORM public.admin_change_ticket_archive(ticket_id_var, before_ticket.version - 1, true);
        RAISE EXCEPTION 'Stale version archived';
    EXCEPTION WHEN SQLSTATE 'P0282' THEN NULL;
    END;
    PERFORM public.admin_change_ticket_archive(ticket_id_var, before_ticket.version, true);
    IF EXISTS (SELECT 1 FROM public.tickets WHERE id = ticket_id_var) THEN
        RAISE EXCEPTION 'Archive leaked into regular admin results';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM public.list_archived_tickets(1) a
                   WHERE a.id = ticket_id_var AND a.version = before_ticket.version + 1
                   AND a.archived_by IS NOT NULL AND a.status = 'closed') THEN
        RAISE EXCEPTION 'Archived entry or actor missing';
    END IF;
    PERFORM set_config('app.archive_parent', ticket_id_var::text, true);
    PERFORM set_config('app.archive_list', 'yes', true);
    IF EXISTS (SELECT 1 FROM public.tickets WHERE id = ticket_id_var) THEN
        RAISE EXCEPTION 'App role bypassed owner-only policy';
    END IF;
    PERFORM set_config('app.archive_parent', '', true);
    PERFORM set_config('app.archive_list', '', true);
    PERFORM set_config('app.user_id', maya::text, true);
    PERFORM set_config('app.role', 'requester', true);
    IF EXISTS (SELECT 1 FROM public.tickets WHERE id = ticket_id_var) THEN
        RAISE EXCEPTION 'Requester still sees archive';
    END IF;
    BEGIN
        PERFORM public.admin_change_ticket_archive(ticket_id_var, before_ticket.version + 1, false);
        RAISE EXCEPTION 'Requester restored ticket';
    EXCEPTION WHEN SQLSTATE 'P0231' THEN NULL;
    END;
    PERFORM set_config('app.user_id', jo::text, true);
    PERFORM set_config('app.role', 'agent', true);
    IF EXISTS (SELECT 1 FROM public.tickets WHERE id = ticket_id_var) THEN
        RAISE EXCEPTION 'Assigned agent still sees archive';
    END IF;
    BEGIN
        PERFORM public.list_archived_tickets(1);
        RAISE EXCEPTION 'Agent listed archive';
    EXCEPTION WHEN SQLSTATE 'P0231' THEN NULL;
    END;
    PERFORM set_config('app.user_id', ari::text, true);
    PERFORM set_config('app.role', 'admin', true);
    PERFORM public.admin_change_ticket_archive(ticket_id_var, before_ticket.version + 1, false);
    SELECT * INTO after_ticket FROM public.tickets WHERE id = ticket_id_var;
    IF NOT FOUND OR after_ticket.version <> before_ticket.version + 2 OR after_ticket.deleted_at IS NOT NULL
       OR (to_jsonb(after_ticket) - ARRAY['version','updated_at','deleted_at'])
       IS DISTINCT FROM (to_jsonb(before_ticket) - ARRAY['version','updated_at','deleted_at']) THEN
        RAISE EXCEPTION 'Restore lost or changed ticket data';
    END IF;
    IF (SELECT count(*) FROM public.audit_log WHERE ticket_id = ticket_id_var
        AND actor_id = ari AND action IN ('ticket_archived','ticket_restored')) <> 2 THEN
        RAISE EXCEPTION 'Archive/restore audit events missing';
    END IF;
    IF EXISTS (SELECT 1 FROM public.list_archived_tickets(1) a WHERE a.id = ticket_id_var) THEN
        RAISE EXCEPTION 'Restored ticket still archived';
    END IF;
    PERFORM set_config('app.user_id', maya::text, true);
    PERFORM set_config('app.role', 'requester', true);
    IF NOT EXISTS (SELECT 1 FROM public.tickets WHERE id = ticket_id_var) THEN
        RAISE EXCEPTION 'Restored ticket not visible to requester';
    END IF;
    RAISE NOTICE 'Archive/restore rollback lab passed';
END $$;
ROLLBACK;
