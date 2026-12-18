-- Optional fixture for testing follow-ups on the local seeded database.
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
     assignee_id, status, created_at, updated_at, cycle_started_at, closed_at)
VALUES
    ('50000000-0000-4000-8000-000000000009', '10000000-0000-4000-8000-000000000002',
     'd216d463-ffff-486f-ae39-9fd066021803', '40000000-0000-4000-8000-000000000001',
     '71906eb5-a775-461a-8c56-7e8169251519', 'Intermittent lab Wi-Fi', 'Wi-Fi dropped in the lab.', 'workaround',
     '10000000-0000-4000-8000-000000000003', 'closed',
     now() - interval '216 hours', now() - interval '192 hours',
     now() - interval '216 hours', now() - interval '192 hours')
ON CONFLICT (id) DO NOTHING;

ALTER TABLE public.resolutions NO FORCE ROW LEVEL SECURITY;
INSERT INTO public.resolutions
    (ticket_id, cycle_no, closed_by, assignee_id, team_id, category_id, cycle_started_at,
     due_at, closed_at, public_summary)
SELECT id, cycle_no, assignee_id, assignee_id, team_id, category_id, cycle_started_at,
       due_at, closed_at, 'Verified the lab Wi-Fi was working after reconnecting.'
FROM public.tickets
WHERE id = '50000000-0000-4000-8000-000000000009'
ON CONFLICT (ticket_id, cycle_no) DO NOTHING;
ALTER TABLE public.resolutions FORCE ROW LEVEL SECURITY;
ALTER TABLE public.tickets FORCE ROW LEVEL SECURITY;
COMMIT;
