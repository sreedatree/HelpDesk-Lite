-- Optional fixture for testing reminders in the seeded local database.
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
    (requester_id, category_id, team_id, request_id, title, description, impact,
     assignee_id, priority, created_at, updated_at, cycle_started_at, sla_started_at, due_at)
VALUES
    ('10000000-0000-4000-8000-000000000001', 'd216d463-ffff-486f-ae39-9fd066021804',
     '40000000-0000-4000-8000-000000000002', gen_random_uuid(), 'Lab monitor flickers',
     'Sample for the deadline reminder window.', 'workaround',
     '10000000-0000-4000-8000-000000000003', 'high',
     now() - interval '195 minutes', now(), now() - interval '195 minutes',
     now() - interval '195 minutes', now() + interval '45 minutes');
ALTER TABLE public.tickets FORCE ROW LEVEL SECURITY;
COMMIT;
