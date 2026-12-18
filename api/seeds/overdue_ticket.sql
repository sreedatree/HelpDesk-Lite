-- Optional fixture for testing the overdue filter in the seeded local database.
\set ON_ERROR_STOP on
BEGIN;
DO $$
BEGIN
    IF current_database() <> 'helpdesk_lite' THEN
        RAISE EXCEPTION 'Use the dedicated local helpdesk_lite database';
    END IF;
END
$$;

ALTER TABLE public.tickets NO FORCE ROW LEVEL SECURITY;
INSERT INTO public.tickets
    (id, requester_id, category_id, team_id, request_id, title, description, impact,
     priority, created_at, updated_at, cycle_started_at, sla_started_at, due_at)
VALUES
    ('50000000-0000-4000-8000-000000000010', '10000000-0000-4000-8000-000000000001',
     'd216d463-ffff-486f-ae39-9fd066021804', '40000000-0000-4000-8000-000000000002',
     '33ddbfb0-e732-4ac2-8dc8-2ce8ee155852', 'Projector won’t turn on',
     'The projector in Lab 204 is unresponsive.', 'blocked', 'high',
     now() - interval '5 hours', now() - interval '5 hours',
     now() - interval '5 hours', now() - interval '5 hours', now() - interval '1 hour')
ON CONFLICT (id) DO NOTHING;
ALTER TABLE public.tickets FORCE ROW LEVEL SECURITY;
COMMIT;
