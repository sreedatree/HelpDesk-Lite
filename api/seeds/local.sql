-- Optional fixtures for a dedicated local development database.
\set ON_ERROR_STOP on
BEGIN;

DO $$
BEGIN
    IF current_database() <> 'helpdesk_lite' THEN
        RAISE EXCEPTION 'Run these fixtures only in the local helpdesk_lite database';
    END IF;
END
$$;

INSERT INTO users (id, tenant_id, entra_oid, display_name, role) VALUES
    ('10000000-0000-4000-8000-000000000001', '20000000-0000-4000-8000-000000000001', '30000000-0000-4000-8000-000000000001', 'Maya', 'requester'),
    ('10000000-0000-4000-8000-000000000002', '20000000-0000-4000-8000-000000000001', '30000000-0000-4000-8000-000000000002', 'Leo', 'requester'),
    ('10000000-0000-4000-8000-000000000003', '20000000-0000-4000-8000-000000000001', '30000000-0000-4000-8000-000000000003', 'Jo', 'agent'),
    ('10000000-0000-4000-8000-000000000004', '20000000-0000-4000-8000-000000000001', '30000000-0000-4000-8000-000000000004', 'Ari', 'admin')
ON CONFLICT (id) DO NOTHING;

INSERT INTO teams (id, name) VALUES
    ('40000000-0000-4000-8000-000000000001', 'Network'),
    ('40000000-0000-4000-8000-000000000002', 'Hardware')
ON CONFLICT (id) DO NOTHING;

INSERT INTO categories (id, name, team_id) VALUES
    ('d216d463-ffff-486f-ae39-9fd066021803', 'Networking', '40000000-0000-4000-8000-000000000001'),
    ('d216d463-ffff-486f-ae39-9fd066021804', 'Hardware', '40000000-0000-4000-8000-000000000002')
ON CONFLICT (id) DO NOTHING;

-- Temporarily allow the schema owner to seed. The DDL lock and rollback
-- keep this change inside the seed transaction.
ALTER TABLE public.team_members NO FORCE ROW LEVEL SECURITY;
INSERT INTO public.team_members (user_id, team_id)
VALUES ('10000000-0000-4000-8000-000000000003', '40000000-0000-4000-8000-000000000002')
ON CONFLICT DO NOTHING;
ALTER TABLE public.team_members FORCE ROW LEVEL SECURITY;

ALTER TABLE public.tickets NO FORCE ROW LEVEL SECURITY;
INSERT INTO public.tickets
    (id, requester_id, category_id, team_id, request_id, title, description, impact, assignee_id)
VALUES
    ('50000000-0000-4000-8000-000000000001', '10000000-0000-4000-8000-000000000001',
     'd216d463-ffff-486f-ae39-9fd066021803', '40000000-0000-4000-8000-000000000001',
     '60000000-0000-4000-8000-000000000001', 'Wi-Fi offline', 'Maya cannot connect.', 'blocked', NULL),
    ('50000000-0000-4000-8000-000000000002', '10000000-0000-4000-8000-000000000002',
     'd216d463-ffff-486f-ae39-9fd066021803', '40000000-0000-4000-8000-000000000001',
     '60000000-0000-4000-8000-000000000002', 'Slow network', 'Leo reports a slowdown.', 'workaround', NULL),
    ('50000000-0000-4000-8000-000000000003', '10000000-0000-4000-8000-000000000001',
     'd216d463-ffff-486f-ae39-9fd066021804', '40000000-0000-4000-8000-000000000002',
     'c0926c7f-f99c-49ea-8178-def163ea203a', 'Printer paper jam', 'The lab printer is jammed.', 'workaround', NULL),
    ('50000000-0000-4000-8000-000000000004', '10000000-0000-4000-8000-000000000002',
     'd216d463-ffff-486f-ae39-9fd066021803', '40000000-0000-4000-8000-000000000001',
     'd98c7ebf-25cc-4b45-b641-9806b578f251', 'Lab network adapter', 'Check the desktop network adapter.', 'workaround',
     '10000000-0000-4000-8000-000000000003')
ON CONFLICT DO NOTHING;
ALTER TABLE public.tickets FORCE ROW LEVEL SECURITY;

COMMIT;
