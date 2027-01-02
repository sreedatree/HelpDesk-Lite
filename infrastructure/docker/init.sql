-- Test-only credentials for an isolated, fictional-data Docker volume.
-- Runs only on initialization of the official PostgreSQL service.
\set ON_ERROR_STOP on
CREATE ROLE helpdesk_owner LOGIN NOSUPERUSER NOCREATEROLE NOCREATEDB NOBYPASSRLS PASSWORD 'compose_owner_only';
CREATE ROLE helpdesk_app LOGIN NOSUPERUSER NOCREATEROLE NOCREATEDB NOBYPASSRLS PASSWORD 'compose_runtime_only';
ALTER DATABASE helpdesk_lite OWNER TO helpdesk_owner;
