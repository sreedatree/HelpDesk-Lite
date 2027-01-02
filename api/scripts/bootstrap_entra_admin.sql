-- Requires an explicit local operator; never run through the application API.
\set ON_ERROR_STOP on
\getenv tenant ENTRA_TENANT_ID
\if :{?tenant}
\else
    \echo 'Source the private Entra development configuration first.'
    \quit
\endif
BEGIN ISOLATION LEVEL READ COMMITTED;
DO $$ BEGIN
    IF current_database() <> 'helpdesk_entra_dev' OR current_user <> 'helpdesk_owner'
        OR session_user <> 'helpdesk_owner' THEN
        RAISE EXCEPTION 'Use helpdesk_owner in helpdesk_entra_dev only';
    END IF;
END $$;
\prompt 'Enter the intended administrator Entra USER Object ID (not an app ID): ' oid
SELECT id, display_name, role, is_active, account_version
FROM public.users
WHERE tenant_id = :'tenant'::uuid AND entra_oid = :'oid'::uuid;
\prompt 'Verify the exact account above. Type PROMOTE to authorize first-admin setup: ' confirmation
SELECT :'confirmation' = 'PROMOTE' AS confirmed \gset
\if :confirmed
    SELECT * FROM public.bootstrap_first_entra_admin(:'tenant'::uuid, :'oid'::uuid);
    COMMIT;
\else
    ROLLBACK;
    \echo 'No account changed.'
\endif
