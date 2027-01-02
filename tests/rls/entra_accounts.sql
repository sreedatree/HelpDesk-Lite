-- Rollback-only synthetic identity mapping checks. Never use a real tenant here.
\set ON_ERROR_STOP on
BEGIN;
DO $$
DECLARE
    tenant constant uuid := '20000000-0000-4000-8000-000000000001';
    ari_oid constant uuid := '30000000-0000-4000-8000-000000000004';
    ari constant uuid := '10000000-0000-4000-8000-000000000004';
    new_oid uuid := gen_random_uuid();
    first_account record;
    returning_account record;
BEGIN
    IF current_user <> 'helpdesk_app' OR current_database() <> 'helpdesk_lite' THEN
        RAISE EXCEPTION 'Run only as helpdesk_app in local helpdesk_lite';
    END IF;
    IF has_table_privilege(current_user,'public.users','INSERT')
        OR has_column_privilege(current_user,'public.users','role','UPDATE')
        OR has_column_privilege(current_user,'public.users','entra_oid','SELECT') THEN
        RAISE EXCEPTION 'Unexpected direct identity privileges';
    END IF;
    SELECT * INTO first_account FROM public.resolve_entra_account(tenant,new_oid,'Synthetic member');
    SELECT * INTO returning_account FROM public.resolve_entra_account(tenant,new_oid,'Different label');
    IF first_account.id IS NULL OR first_account.role <> 'requester' OR NOT first_account.is_active
        OR returning_account.id IS DISTINCT FROM first_account.id THEN
        RAISE EXCEPTION 'Provisioning or stable returning ID failed';
    END IF;
    SELECT * INTO returning_account FROM public.resolve_entra_account(tenant,ari_oid,'Not a role input');
    IF returning_account.id <> ari OR returning_account.role <> 'admin' OR NOT returning_account.is_active THEN
        RAISE EXCEPTION 'Returning admin role not preserved';
    END IF;
    PERFORM set_config('app.user_id',ari::text,true);
    PERFORM set_config('app.role','admin',true);
    PERFORM public.admin_change_account(first_account.id,1,'agent',false);
    SELECT * INTO returning_account FROM public.resolve_entra_account(tenant,new_oid,'Synthetic member');
    IF returning_account.role <> 'agent' OR returning_account.is_active THEN
        RAISE EXCEPTION 'Returning identity overwrote role or activation';
    END IF;
    BEGIN
        PERFORM public.resolve_entra_account(gen_random_uuid(),gen_random_uuid(),'Wrong tenant');
        RAISE EXCEPTION 'Mixed tenant allowed';
    EXCEPTION WHEN SQLSTATE 'P0261' THEN NULL;
    END;
    RAISE NOTICE 'Entra account mapping lab passed';
END;
$$;
ROLLBACK;
