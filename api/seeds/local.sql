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
    ('10000000-0000-4000-8000-000000000002', '20000000-0000-4000-8000-000000000001', '30000000-0000-4000-8000-000000000002', 'Leo', 'requester')
ON CONFLICT (id) DO NOTHING;

INSERT INTO teams (id, name) VALUES
    ('40000000-0000-4000-8000-000000000001', 'Network')
ON CONFLICT (id) DO NOTHING;

INSERT INTO categories (id, name, team_id) VALUES
    ('d216d463-ffff-486f-ae39-9fd066021803', 'Networking', '40000000-0000-4000-8000-000000000001')
ON CONFLICT (id) DO NOTHING;

-- Temporarily allow the schema owner to seed. The DDL lock and rollback
-- keep this change inside the seed transaction.
ALTER TABLE public.tickets NO FORCE ROW LEVEL SECURITY;
INSERT INTO public.tickets
    (id, requester_id, category_id, team_id, request_id, title, description, impact)
VALUES
    ('50000000-0000-4000-8000-000000000001', '10000000-0000-4000-8000-000000000001',
     'd216d463-ffff-486f-ae39-9fd066021803', '40000000-0000-4000-8000-000000000001',
     '60000000-0000-4000-8000-000000000001', 'Wi-Fi offline', 'Maya cannot connect.', 'blocked'),
    ('50000000-0000-4000-8000-000000000002', '10000000-0000-4000-8000-000000000002',
     'd216d463-ffff-486f-ae39-9fd066021803', '40000000-0000-4000-8000-000000000001',
     '60000000-0000-4000-8000-000000000002', 'Slow network', 'Leo reports a slowdown.', 'workaround')
ON CONFLICT DO NOTHING;
ALTER TABLE public.tickets FORCE ROW LEVEL SECURITY;

COMMIT;
