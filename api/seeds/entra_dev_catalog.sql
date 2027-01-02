-- Synthetic routing only. Never create fictional users in the Entra database.
\set ON_ERROR_STOP on
BEGIN;
DO $$
BEGIN
    IF current_database() <> 'helpdesk_entra_dev' OR current_user <> 'helpdesk_owner' THEN
        RAISE EXCEPTION 'Use helpdesk_owner in helpdesk_entra_dev only';
    END IF;
END $$;

INSERT INTO public.teams(id, name) VALUES
    ('40000000-0000-4000-8000-000000000001', 'Network'),
    ('40000000-0000-4000-8000-000000000002', 'Hardware')
ON CONFLICT (id) DO NOTHING;
INSERT INTO public.categories(id, name, team_id) VALUES
    ('d216d463-ffff-486f-ae39-9fd066021803', 'Networking', '40000000-0000-4000-8000-000000000001'),
    ('d216d463-ffff-486f-ae39-9fd066021804', 'Hardware', '40000000-0000-4000-8000-000000000002')
ON CONFLICT (id) DO NOTHING;
COMMIT;
