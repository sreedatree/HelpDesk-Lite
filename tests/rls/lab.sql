-- Disposable PostgreSQL database only. Run as a setup role with CREATEROLE.
-- All fixtures and roles roll back. Assertions execute as a restricted role.
\set ON_ERROR_STOP on
BEGIN;
CREATE ROLE hd_lab_reader NOLOGIN NOSUPERUSER NOBYPASSRLS;
GRANT hd_lab_reader TO CURRENT_USER;
CREATE SCHEMA hd_lab;
SET LOCAL search_path = hd_lab, pg_catalog;
GRANT USAGE ON SCHEMA hd_lab TO hd_lab_reader;
-- Short text IDs stand in for application UUIDs.
CREATE TABLE team_members (user_id text, team_id text, PRIMARY KEY(user_id,team_id));
CREATE TABLE tickets (id text PRIMARY KEY, requester_id text NOT NULL,
  team_id text NOT NULL, assignee_id text, deleted_at timestamptz);
CREATE TABLE comments (id text PRIMARY KEY, ticket_id text REFERENCES tickets,
  is_internal boolean NOT NULL);
INSERT INTO team_members VALUES ('Jo','Hardware'),('Kim','Network');
INSERT INTO tickets VALUES
 ('T1','Maya','Hardware',NULL,NULL),
 ('T2','Leo','Network',NULL,NULL),
 ('T3','Leo','Network','Jo',NULL),
 ('T4','Maya','Hardware','Jo',now());
INSERT INTO comments VALUES ('public','T1',false),('staff','T1',true),('hidden','T2',false);
CREATE FUNCTION app_user_id() RETURNS text LANGUAGE sql STABLE AS
$$ SELECT NULLIF(current_setting('app.user_id',true),'') $$;
CREATE FUNCTION app_role() RETURNS text LANGUAGE sql STABLE AS
$$ SELECT NULLIF(current_setting('app.role',true),'') $$;

ALTER TABLE team_members ENABLE ROW LEVEL SECURITY;
ALTER TABLE team_members FORCE ROW LEVEL SECURITY;
ALTER TABLE tickets ENABLE ROW LEVEL SECURITY;
ALTER TABLE tickets FORCE ROW LEVEL SECURITY;
ALTER TABLE comments ENABLE ROW LEVEL SECURITY;
ALTER TABLE comments FORCE ROW LEVEL SECURITY;
GRANT SELECT ON team_members,tickets,comments TO hd_lab_reader;

CREATE POLICY own_membership ON team_members FOR SELECT TO hd_lab_reader
USING (app_role() = 'agent' AND user_id = app_user_id());

CREATE POLICY ticket_read ON tickets FOR SELECT TO hd_lab_reader
USING (
  app_user_id() IS NOT NULL AND deleted_at IS NULL AND (
    (app_role() = 'requester' AND requester_id = app_user_id())
    OR (app_role() = 'agent' AND (
      assignee_id = app_user_id()
      OR EXISTS (SELECT 1 FROM team_members m
                 WHERE m.team_id = tickets.team_id AND m.user_id = app_user_id())
    ))
    OR app_role() = 'admin'
  )
);

CREATE POLICY comment_read ON comments FOR SELECT TO hd_lab_reader
USING (
  EXISTS (SELECT 1 FROM tickets t WHERE t.id = comments.ticket_id)
  AND (NOT is_internal OR app_role() IN ('agent','admin'))
);

SET LOCAL ROLE hd_lab_reader;
DO $test$
DECLARE
  sample record;
  actual text;
BEGIN
  IF current_user <> 'hd_lab_reader' OR NOT row_security_active('tickets')
    OR NOT row_security_active('comments') OR NOT row_security_active('team_members')
  THEN RAISE EXCEPTION 'RLS is not active for the test role'; END IF;
  FOR sample IN SELECT * FROM (VALUES
    ('Maya','requester','T1','public'),
    ('Leo','requester','T2,T3','hidden'),
    ('Jo','agent','T1,T3','public,staff'),
    ('Kim','agent','T2,T3','hidden'),
    ('Ari','admin','T1,T2,T3','hidden,public,staff'),
    ('','admin','',''),('Maya','unknown','',''),('','','','')
  ) AS x(uid,role_name,expected,notes)
  LOOP
    PERFORM set_config('app.user_id',sample.uid,true);
    PERFORM set_config('app.role',sample.role_name,true);
    SELECT coalesce(string_agg(id,',' ORDER BY id COLLATE "C"),'') INTO actual FROM tickets;
    IF actual <> sample.expected THEN RAISE EXCEPTION 'Ticket mismatch for %: %',sample.uid,actual; END IF;
    SELECT coalesce(string_agg(id,',' ORDER BY id COLLATE "C"),'') INTO actual FROM comments;
    IF actual <> sample.notes THEN RAISE EXCEPTION 'Comment mismatch for %: %',sample.uid,actual; END IF;
  END LOOP;
END
$test$;
ROLLBACK;
