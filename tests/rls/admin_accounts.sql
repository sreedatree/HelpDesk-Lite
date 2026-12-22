-- Rollback-only checks on existing fictional accounts. All changes are reverted.
\set ON_ERROR_STOP on
BEGIN;
DO $$
DECLARE
    ari constant uuid := '10000000-0000-4000-8000-000000000004';
    maya constant uuid := '10000000-0000-4000-8000-000000000001';
    leo constant uuid := '10000000-0000-4000-8000-000000000002';
    jo constant uuid := '10000000-0000-4000-8000-000000000003';
    mv integer; av integer; audit_before integer; changed record;
BEGIN
    IF current_user <> 'helpdesk_app' OR current_database() <> 'helpdesk_lite' THEN
        RAISE EXCEPTION 'Run only as helpdesk_app in local helpdesk_lite';
    END IF;
    IF has_column_privilege(current_user, 'public.users', 'display_name', 'SELECT')
        OR has_column_privilege(current_user, 'public.users', 'role', 'UPDATE')
        OR has_table_privilege(current_user, 'public.account_audit_log', 'SELECT')
        OR has_table_privilege(current_user, 'public.account_audit_log', 'INSERT') THEN
        RAISE EXCEPTION 'Unexpected direct account or audit privilege';
    END IF;
    PERFORM set_config('app.user_id', maya::text, true);
    PERFORM set_config('app.role', 'requester', true);
    BEGIN PERFORM public.list_admin_accounts(1, ''); RAISE EXCEPTION 'Requester directory allowed';
    EXCEPTION WHEN SQLSTATE 'P0231' THEN NULL; END;
    BEGIN PERFORM public.admin_change_account(maya, 1, 'admin', true); RAISE EXCEPTION 'Self promotion allowed';
    EXCEPTION WHEN SQLSTATE 'P0231' THEN NULL; END;
    BEGIN PERFORM public.list_account_audit(maya, 1); RAISE EXCEPTION 'Requester audit allowed';
    EXCEPTION WHEN SQLSTATE 'P0231' THEN NULL; END;
    PERFORM set_config('app.role', 'admin', true);
    BEGIN PERFORM public.list_admin_accounts(1, ''); RAISE EXCEPTION 'Forged admin allowed';
    EXCEPTION WHEN SQLSTATE 'P0231' THEN NULL; END;
    PERFORM set_config('app.user_id', jo::text, true);
    PERFORM set_config('app.role', 'agent', true);
    BEGIN PERFORM public.admin_change_account(leo, 1, 'admin', true); RAISE EXCEPTION 'Agent change allowed';
    EXCEPTION WHEN SQLSTATE 'P0231' THEN NULL; END;
    PERFORM set_config('app.user_id', ari::text, true);
    PERFORM set_config('app.role', 'admin', true);
    SELECT version INTO av FROM public.list_admin_accounts(1, 'Ari') WHERE id = ari AND role = 'admin' AND is_active;
    SELECT version INTO mv FROM public.list_admin_accounts(1, 'Maya') WHERE id = maya AND role = 'requester' AND is_active;
    IF av IS NULL OR mv IS NULL THEN RAISE EXCEPTION 'Restore Ari active admin and Maya active requester fixtures before lab'; END IF;
    IF NOT EXISTS (SELECT id FROM public.list_admin_accounts(1, '') WHERE id = leo) THEN RAISE EXCEPTION 'Directory missing Leo'; END IF;
    SELECT count(*) INTO audit_before FROM public.list_account_audit(maya, 1);
    -- Existing historical rows may span pages; compare the newest event for the actual write.
    SELECT * INTO changed FROM public.admin_change_account(maya, mv, 'agent', true);
    IF changed.role <> 'agent' OR changed.version <> mv + 1 THEN RAISE EXCEPTION 'Promotion failed'; END IF;
    PERFORM public.admin_change_account(maya, mv + 1, 'agent', true);
    IF NOT EXISTS (SELECT id FROM public.list_account_audit(maya, 1) WHERE actor_id = ari AND changed_fields = '{"role":{"from":"requester","to":"agent"}}'::jsonb) THEN
        RAISE EXCEPTION 'Promotion audit missing';
    END IF;
    IF audit_before < 25 AND (SELECT count(*) FROM public.list_account_audit(maya, 1)) <> audit_before + 1 THEN
        RAISE EXCEPTION 'No-op wrote duplicate audit';
    END IF;
    BEGIN PERFORM public.admin_change_account(maya, mv, 'requester', true); RAISE EXCEPTION 'Stale version accepted';
    EXCEPTION WHEN SQLSTATE 'P0233' THEN NULL; END;
    SELECT * INTO changed FROM public.admin_change_account(maya, mv + 1, 'agent', false);
    IF changed.is_active OR changed.version <> mv + 2 THEN RAISE EXCEPTION 'Deactivation failed'; END IF;
    PERFORM set_config('app.user_id', maya::text, true);
    PERFORM set_config('app.role', 'agent', true);
    IF NOT EXISTS (SELECT id FROM public.users WHERE id = maya AND NOT is_active AND role = 'agent') THEN RAISE EXCEPTION 'Account lookup stale'; END IF;
    PERFORM set_config('app.role', 'admin', true);
    BEGIN PERFORM public.list_admin_accounts(1, ''); RAISE EXCEPTION 'Inactive forged admin allowed';
    EXCEPTION WHEN SQLSTATE 'P0231' THEN NULL; END;
    PERFORM set_config('app.user_id', ari::text, true);
    PERFORM public.admin_change_account(maya, mv + 2, 'requester', true);
    -- Standard fixture has one active admin. Fail safely if other admins were added.
    IF EXISTS (SELECT id FROM public.list_admin_accounts(1, '') WHERE role = 'admin' AND is_active AND id <> ari) THEN
        RAISE EXCEPTION 'Restore single-admin fixture before last-admin test';
    END IF;
    BEGIN PERFORM public.admin_change_account(ari, av, 'requester', true); RAISE EXCEPTION 'Last admin demoted';
    EXCEPTION WHEN SQLSTATE 'P0234' THEN NULL; END;
    BEGIN PERFORM public.admin_change_account(ari, av, 'admin', false); RAISE EXCEPTION 'Last admin deactivated';
    EXCEPTION WHEN SQLSTATE 'P0234' THEN NULL; END;
    PERFORM public.admin_change_account(maya, mv + 3, 'admin', true);
    PERFORM public.admin_change_account(ari, av, 'agent', true);
    BEGIN PERFORM public.list_admin_accounts(1, ''); RAISE EXCEPTION 'Demoted admin retained directory';
    EXCEPTION WHEN SQLSTATE 'P0231' THEN NULL; END;
    PERFORM set_config('app.user_id', maya::text, true);
    PERFORM public.admin_change_account(ari, av + 1, 'admin', true);
    PERFORM public.admin_change_account(maya, mv + 4, 'requester', true);
    BEGIN PERFORM public.list_account_audit(maya, 1); RAISE EXCEPTION 'Self-demoted admin retained audit';
    EXCEPTION WHEN SQLSTATE 'P0231' THEN NULL; END;
    RAISE NOTICE 'Account management, permission, version, audit and last-active-admin checks passed; rolling back';
END;
$$;
ROLLBACK;
