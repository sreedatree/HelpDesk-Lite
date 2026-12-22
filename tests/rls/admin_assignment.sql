-- Rollback-only assignment acceptance lab. Run as helpdesk_app after seeding Kim.
\set ON_ERROR_STOP on
BEGIN;
DO $$
DECLARE
    maya constant uuid := '10000000-0000-4000-8000-000000000001';
    leo constant uuid := '10000000-0000-4000-8000-000000000002';
    jo constant uuid := '10000000-0000-4000-8000-000000000003';
    ari constant uuid := '10000000-0000-4000-8000-000000000004';
    kim constant uuid := '10000000-0000-4000-8000-000000000005';
    network constant uuid := '40000000-0000-4000-8000-000000000001';
    ticket_id_var uuid;
    before_assignment record;
    after_assignment record;
BEGIN
    IF current_user <> 'helpdesk_app' OR current_database() <> 'helpdesk_lite' THEN
        RAISE EXCEPTION 'Run only as helpdesk_app in local helpdesk_lite';
    END IF;
    IF has_column_privilege(current_user, 'public.users', 'display_name', 'SELECT') THEN
        RAISE EXCEPTION 'Unexpected direct directory privilege';
    END IF;

    PERFORM set_config('app.user_id', maya::text, true);
    PERFORM set_config('app.role', 'requester', true);
    INSERT INTO public.tickets (requester_id, category_id, team_id, request_id, title, description, impact)
        VALUES (maya, 'd216d463-ffff-486f-ae39-9fd066021803', network, gen_random_uuid(),
                'Rollback assignment lab', 'Synthetic example', 'minor')
        RETURNING id INTO ticket_id_var;
    BEGIN
        PERFORM public.list_assignment_agents();
        RAISE EXCEPTION 'Requester accessed directory';
    EXCEPTION WHEN SQLSTATE 'P0223' THEN NULL;
    END;
    BEGIN
        PERFORM public.admin_assign_ticket(ticket_id_var, 1, jo);
        RAISE EXCEPTION 'Requester assigned ticket';
    EXCEPTION WHEN SQLSTATE 'P0223' THEN NULL;
    END;

    PERFORM set_config('app.user_id', ari::text, true);
    PERFORM set_config('app.role', 'admin', true);
    IF NOT EXISTS (SELECT id FROM public.list_assignment_agents() WHERE id = jo)
       OR NOT EXISTS (SELECT id FROM public.list_assignment_agents() WHERE id = kim)
       OR EXISTS (SELECT id FROM public.list_assignment_agents() WHERE id IN (maya, leo, ari)) THEN
        RAISE EXCEPTION 'Active agent directory is incorrect; seed Kim and check fixture roles';
    END IF;
    BEGIN
        PERFORM public.admin_assign_ticket(ticket_id_var, 1, maya);
        RAISE EXCEPTION 'Requester accepted as assignee';
    EXCEPTION WHEN SQLSTATE 'P0222' THEN NULL;
    END;
    BEGIN
        PERFORM public.admin_assign_ticket(ticket_id_var, 1, gen_random_uuid());
        RAISE EXCEPTION 'Nonexistent assignee accepted';
    EXCEPTION WHEN SQLSTATE 'P0222' THEN NULL;
    END;
    BEGIN
        PERFORM public.admin_assign_ticket(gen_random_uuid(), 1, jo);
        RAISE EXCEPTION 'Missing ticket accepted';
    EXCEPTION WHEN SQLSTATE 'P0221' THEN NULL;
    END;
    -- Owner-only policy cannot be activated by the restricted role.
    BEGIN
        PERFORM set_config('app.assignment_parent', ticket_id_var::text, true);
        UPDATE public.tickets SET assignee_id = jo, version = version + 1, updated_at = now()
        WHERE id = ticket_id_var;
        IF FOUND THEN RAISE EXCEPTION 'Direct admin assignment unexpectedly succeeded'; END IF;
    EXCEPTION WHEN check_violation OR insufficient_privilege THEN NULL;
    END;
    PERFORM set_config('app.assignment_parent', '', true);
    PERFORM public.admin_assign_ticket(ticket_id_var, 1, jo);
    IF COALESCE(current_setting('app.assignment_parent', true), '') <> '' THEN
        RAISE EXCEPTION 'Assignment scope was not restored';
    END IF;
    IF NOT EXISTS (SELECT id FROM public.tickets WHERE id = ticket_id_var AND assignee_id = jo
                   AND status = 'open' AND team_id = network AND version = 2) THEN
        RAISE EXCEPTION 'Initial assignment failed or changed routing/status';
    END IF;
    IF NOT EXISTS (SELECT id FROM public.audit_log WHERE ticket_id = ticket_id_var
                   AND action = 'ticket_assigned' AND actor_id = ari
                   AND changed_fields->'assignee_id'->>'to' = jo::text) THEN
        RAISE EXCEPTION 'Assignment audit missing';
    END IF;
    -- Same agent with current version is a no-op, not a second audit event.
    PERFORM public.admin_assign_ticket(ticket_id_var, 2, jo);
    IF (SELECT count(id) FROM public.audit_log WHERE ticket_id = ticket_id_var AND action = 'ticket_assigned') <> 1
       OR (SELECT version FROM public.tickets WHERE id = ticket_id_var) <> 2 THEN
        RAISE EXCEPTION 'Same-agent retry changed ticket or audit';
    END IF;
    BEGIN
        PERFORM public.admin_assign_ticket(ticket_id_var, 1, kim);
        RAISE EXCEPTION 'Stale version accepted';
    EXCEPTION WHEN SQLSTATE 'P0224' THEN NULL;
    END;

    PERFORM set_config('app.user_id', jo::text, true);
    PERFORM set_config('app.role', 'agent', true);
    IF NOT EXISTS (SELECT id FROM public.tickets WHERE id = ticket_id_var) THEN
        RAISE EXCEPTION 'Cross-team assignee cannot see ticket';
    END IF;
    BEGIN
        PERFORM public.admin_assign_ticket(ticket_id_var, 2, kim);
        RAISE EXCEPTION 'Agent reassigned ticket';
    EXCEPTION WHEN SQLSTATE 'P0223' THEN NULL;
    END;
    UPDATE public.tickets SET priority = 'high', version = version + 1, updated_at = now() WHERE id = ticket_id_var;
    IF NOT FOUND THEN RAISE EXCEPTION 'Assigned agent priority failed'; END IF;
    UPDATE public.tickets SET status = 'in_progress', version = version + 1, updated_at = now() WHERE id = ticket_id_var;
    IF NOT FOUND THEN RAISE EXCEPTION 'Assigned agent start failed'; END IF;
    SELECT status, team_id, category_id, requester_id, priority, sla_started_at, due_at,
           cycle_started_at, cycle_no, version INTO before_assignment FROM public.tickets WHERE id = ticket_id_var;

    PERFORM set_config('app.user_id', ari::text, true);
    PERFORM set_config('app.role', 'admin', true);
    PERFORM public.admin_assign_ticket(ticket_id_var, before_assignment.version, kim);
    SELECT status, team_id, category_id, requester_id, priority, sla_started_at, due_at,
           cycle_started_at, cycle_no, version INTO after_assignment FROM public.tickets WHERE id = ticket_id_var;
    IF ROW(after_assignment.status, after_assignment.team_id, after_assignment.category_id,
          after_assignment.requester_id, after_assignment.priority, after_assignment.sla_started_at,
          after_assignment.due_at, after_assignment.cycle_started_at, after_assignment.cycle_no)
       IS DISTINCT FROM
       ROW(before_assignment.status, before_assignment.team_id, before_assignment.category_id,
          before_assignment.requester_id, before_assignment.priority, before_assignment.sla_started_at,
          before_assignment.due_at, before_assignment.cycle_started_at, before_assignment.cycle_no)
       OR after_assignment.version <> before_assignment.version + 1 THEN
        RAISE EXCEPTION 'Reassignment changed routing, state, priority, SLA or version incorrectly';
    END IF;
    IF NOT EXISTS (SELECT id FROM public.audit_log WHERE ticket_id = ticket_id_var
                   AND action = 'ticket_reassigned' AND actor_id = ari
                   AND changed_fields->'assignee_id'->>'from' = jo::text
                   AND changed_fields->'assignee_id'->>'to' = kim::text) THEN
        RAISE EXCEPTION 'Reassignment audit missing';
    END IF;

    PERFORM set_config('app.user_id', jo::text, true);
    PERFORM set_config('app.role', 'agent', true);
    IF EXISTS (SELECT id FROM public.tickets WHERE id = ticket_id_var) THEN
        RAISE EXCEPTION 'Former cross-team assignee still sees ticket';
    END IF;
    PERFORM set_config('app.user_id', kim::text, true);
    IF NOT EXISTS (SELECT id FROM public.tickets WHERE id = ticket_id_var AND assignee_id = kim) THEN
        RAISE EXCEPTION 'New assignee cannot see ticket';
    END IF;
    UPDATE public.tickets SET status = 'closed', closed_at = now(), version = version + 1, updated_at = now()
    WHERE id = ticket_id_var;
    IF NOT FOUND THEN RAISE EXCEPTION 'New assignee cannot close fixture'; END IF;
    PERFORM set_config('app.user_id', ari::text, true);
    PERFORM set_config('app.role', 'admin', true);
    BEGIN
        PERFORM public.admin_assign_ticket(ticket_id_var, after_assignment.version + 1, jo);
        RAISE EXCEPTION 'Closed ticket accepted reassignment';
    EXCEPTION WHEN SQLSTATE 'P0224' THEN NULL;
    END;
    PERFORM set_config('app.user_id', maya::text, true);
    BEGIN
        PERFORM public.list_assignment_agents();
        RAISE EXCEPTION 'Forged admin role exposed directory';
    EXCEPTION WHEN SQLSTATE 'P0223' THEN NULL;
    END;
    BEGIN
        PERFORM public.admin_assign_ticket(ticket_id_var, 1, jo);
        RAISE EXCEPTION 'Forged admin role permitted assignment';
    EXCEPTION WHEN SQLSTATE 'P0223' THEN NULL;
    END;
    PERFORM set_config('app.user_id', '', true);
    PERFORM set_config('app.role', '', true);
    BEGIN
        PERFORM public.list_assignment_agents();
        RAISE EXCEPTION 'Missing identity exposed directory';
    EXCEPTION WHEN SQLSTATE 'P0223' THEN NULL;
    END;
    RAISE NOTICE 'Admin assignment, version, audit, SLA and cross-team RLS checks passed; rolling back fixtures';
END;
$$;
ROLLBACK;
