-- Before real bootstrap only. Synthetic accounts are created and rolled back.
\set ON_ERROR_STOP on
\getenv tenant ENTRA_TENANT_ID
\if :{?tenant}
\else
    \echo 'Source the private Entra development configuration first.'
    \quit
\endif
BEGIN ISOLATION LEVEL READ COMMITTED;
SELECT set_config('helpdesk.test_tenant', :'tenant', true) IS NOT NULL AS configured;
DO $$
DECLARE
    tenant uuid := current_setting('helpdesk.test_tenant')::uuid;
    first_oid uuid := gen_random_uuid();
    second_oid uuid := gen_random_uuid();
    first_account record;
    second_account record;
    promoted record;
    audit record;
BEGIN
    IF current_database() <> 'helpdesk_entra_dev' OR current_user <> 'helpdesk_owner'
        OR session_user <> 'helpdesk_owner' THEN
        RAISE EXCEPTION 'Run only as the Entra database owner';
    END IF;
    IF EXISTS (SELECT 1 FROM public.users WHERE role = 'admin')
        OR EXISTS (SELECT 1 FROM public.account_audit_log WHERE actor_id IS NULL) THEN
        RAISE EXCEPTION 'Run this rollback lab before real bootstrap';
    END IF;
    IF has_function_privilege('helpdesk_app', 'public.bootstrap_first_entra_admin(uuid,uuid)', 'EXECUTE')
        OR EXISTS (SELECT 1 FROM pg_proc p CROSS JOIN LATERAL aclexplode(
            coalesce(p.proacl, acldefault('f',p.proowner))) a
            WHERE p.oid = 'public.bootstrap_first_entra_admin(uuid,uuid)'::regprocedure
              AND a.grantee = 0 AND a.privilege_type = 'EXECUTE') THEN
        RAISE EXCEPTION 'Bootstrap executable by runtime role or PUBLIC';
    END IF;
    BEGIN
        PERFORM public.bootstrap_first_entra_admin(tenant,gen_random_uuid());
        RAISE EXCEPTION 'Unregistered target accepted';
    EXCEPTION WHEN SQLSTATE 'P0272' THEN NULL;
    END;
    SELECT * INTO first_account FROM public.resolve_entra_account(tenant,first_oid,'Synthetic bootstrap member');
    SELECT * INTO second_account FROM public.resolve_entra_account(tenant,second_oid,'Synthetic other member');
    BEGIN
        PERFORM public.bootstrap_first_entra_admin(gen_random_uuid(),first_oid);
        RAISE EXCEPTION 'Wrong tenant accepted';
    EXCEPTION WHEN SQLSTATE 'P0261' THEN NULL;
    END;
    UPDATE public.users SET is_active = false WHERE id = second_account.id;
    BEGIN
        PERFORM public.bootstrap_first_entra_admin(tenant,second_oid);
        RAISE EXCEPTION 'Inactive target accepted';
    EXCEPTION WHEN SQLSTATE 'P0272' THEN NULL;
    END;
    UPDATE public.users SET is_active = true WHERE id = second_account.id;
    SELECT * INTO promoted FROM public.bootstrap_first_entra_admin(tenant,first_oid);
    IF promoted.id <> first_account.id OR promoted.role <> 'admin' OR promoted.version <> 2
        OR NOT promoted.is_active THEN
        RAISE EXCEPTION 'First-admin result incorrect';
    END IF;
    PERFORM set_config('app.user_id', promoted.id::text,true);
    PERFORM set_config('app.role','admin',true);
    SELECT * INTO audit FROM public.list_account_audit(promoted.id,1);
    IF NOT FOUND OR audit.actor_id IS NOT NULL OR audit.actor_name <> 'Database owner bootstrap'
        OR audit.changed_fields <> '{"role":{"from":"requester","to":"admin"}}'::jsonb THEN
        RAISE EXCEPTION 'Bootstrap audit missing or incorrect';
    END IF;
    BEGIN
        PERFORM public.bootstrap_first_entra_admin(tenant,second_oid);
        RAISE EXCEPTION 'Repeated bootstrap accepted';
    EXCEPTION WHEN SQLSTATE 'P0271' THEN NULL;
    END;
    -- The audit marker also closes bootstrap if an owner later demotes all admins.
    UPDATE public.users SET role = 'requester' WHERE id = promoted.id;
    BEGIN
        PERFORM public.bootstrap_first_entra_admin(tenant,second_oid);
        RAISE EXCEPTION 'Bootstrap reopened after admin removal';
    EXCEPTION WHEN SQLSTATE 'P0271' THEN NULL;
    END;
    RAISE NOTICE 'First administrator bootstrap lab passed';
END;
$$;
ROLLBACK;
