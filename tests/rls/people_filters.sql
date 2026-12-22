-- Run as helpdesk_app against the migrated, seeded local development DB.
-- Read-only check: compare the SECURITY DEFINER function to actual ticket RLS.
\set ON_ERROR_STOP on
BEGIN READ ONLY;
DO $$
DECLARE
    fixture record;
BEGIN
    IF current_user <> 'helpdesk_app' THEN
        RAISE EXCEPTION 'Run as the restricted helpdesk_app role';
    END IF;

    FOR fixture IN SELECT * FROM (VALUES
        ('10000000-0000-4000-8000-000000000001', 'requester'),
        ('10000000-0000-4000-8000-000000000002', 'requester'),
        ('10000000-0000-4000-8000-000000000003', 'agent'),
        ('10000000-0000-4000-8000-000000000004', 'admin')
    ) AS accounts(id, role)
    LOOP
        PERFORM set_config('app.user_id', fixture.id, true);
        PERFORM set_config('app.role', fixture.role, true);
        -- Challenge the function with unrelated owner scan flags enabled.
        PERFORM set_config('app.people_filter_scan', 'off', true);
        PERFORM set_config('app.deadline_scan', 'on', true);
        PERFORM set_config('app.escalation_scan', 'on', true);
        IF EXISTS (
            WITH expected AS (
                SELECT DISTINCT requester_id AS id, 'requester'::text AS kind FROM public.tickets
                UNION
                SELECT DISTINCT assignee_id AS id, 'assignee'::text AS kind FROM public.tickets
                WHERE assignee_id IS NOT NULL
            ), actual AS (
                SELECT id, kind FROM public.list_ticket_people_options()
            )
            (SELECT * FROM expected EXCEPT SELECT * FROM actual)
            UNION ALL
            (SELECT * FROM actual EXCEPT SELECT * FROM expected)
        ) THEN
            RAISE EXCEPTION 'People options do not match ticket RLS for %', fixture.id;
        END IF;
        IF current_setting('app.people_filter_scan', true) <> 'off'
            OR current_setting('app.deadline_scan', true) <> 'on'
            OR current_setting('app.escalation_scan', true) <> 'on' THEN
            RAISE EXCEPTION 'Function did not restore caller scan flags';
        END IF;
        RAISE NOTICE 'People options match ticket RLS for % (%)', fixture.id, fixture.role;
    END LOOP;

    -- Fake an admin role for Maya. The function must reject role mismatch.
    PERFORM set_config('app.user_id', '10000000-0000-4000-8000-000000000001', true);
    PERFORM set_config('app.role', 'admin', true);
    IF EXISTS (SELECT 1 FROM public.list_ticket_people_options()) THEN
        RAISE EXCEPTION 'Role mismatch exposed people options';
    END IF;

    PERFORM set_config('app.user_id', '', true);
    PERFORM set_config('app.role', '', true);
    IF EXISTS (SELECT 1 FROM public.list_ticket_people_options()) THEN
        RAISE EXCEPTION 'Missing identity exposed people options';
    END IF;
    IF has_column_privilege(current_user, 'public.users', 'display_name', 'SELECT') THEN
        RAISE EXCEPTION 'Application role has unexpected direct display-name access';
    END IF;
    RAISE NOTICE 'Missing identity, forged role and direct user-name access checks passed';
END;
$$;
ROLLBACK;
