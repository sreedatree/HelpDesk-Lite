-- Add the fictional Network agent to an existing local development database.
\set ON_ERROR_STOP on
BEGIN;
DO $$
BEGIN
    IF current_database() <> 'helpdesk_lite' OR current_user <> 'helpdesk_owner' THEN
        RAISE EXCEPTION 'Run only as helpdesk_owner in the local helpdesk_lite database';
    END IF;
END
$$;
INSERT INTO public.users (id, tenant_id, entra_oid, display_name, role)
VALUES ('10000000-0000-4000-8000-000000000005', '20000000-0000-4000-8000-000000000001',
        '30000000-0000-4000-8000-000000000005', 'Kim', 'agent')
ON CONFLICT (id) DO NOTHING;

ALTER TABLE public.team_members NO FORCE ROW LEVEL SECURITY;
INSERT INTO public.team_members (user_id, team_id)
VALUES ('10000000-0000-4000-8000-000000000005', '40000000-0000-4000-8000-000000000001')
ON CONFLICT DO NOTHING;
ALTER TABLE public.team_members FORCE ROW LEVEL SECURITY;
COMMIT;
