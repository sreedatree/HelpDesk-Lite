"""Admin-only active agent directory and atomic ticket assignment."""

from alembic import op

revision = "0022_admin_ticket_assignment"
down_revision = "0021_ticket_attachments"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # No additional app-role table mutation or directory read grants. Only
    # the migration owner can use these narrowly scoped FORCE RLS policies.
    op.execute("""
        CREATE POLICY assignment_parent_read ON public.tickets FOR SELECT TO CURRENT_USER
        USING (
            current_setting('app.role', true) = 'admin'
            AND id = NULLIF(current_setting('app.assignment_parent', true), '')::uuid
            AND deleted_at IS NULL
        )
    """)
    op.execute("""
        CREATE POLICY assignment_parent_update ON public.tickets FOR UPDATE TO CURRENT_USER
        USING (
            current_setting('app.role', true) = 'admin'
            AND id = NULLIF(current_setting('app.assignment_parent', true), '')::uuid
            AND deleted_at IS NULL AND status IN ('open', 'in_progress')
        )
        WITH CHECK (
            current_setting('app.role', true) = 'admin'
            AND id = NULLIF(current_setting('app.assignment_parent', true), '')::uuid
            AND deleted_at IS NULL AND status IN ('open', 'in_progress')
            AND assignee_id IS NOT NULL
        )
    """)
    op.execute("""
        CREATE POLICY assignment_audit_insert ON public.audit_log FOR INSERT TO CURRENT_USER
        WITH CHECK (
            current_setting('app.role', true) = 'admin'
            AND actor_id = NULLIF(current_setting('app.user_id', true), '')::uuid
            AND ticket_id = NULLIF(current_setting('app.assignment_parent', true), '')::uuid
            AND action IN ('ticket_assigned', 'ticket_reassigned')
        )
    """)
    op.execute("""
        CREATE FUNCTION public.list_assignment_agents()
        RETURNS TABLE(id uuid, name text)
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM public.users AS account
                WHERE account.id = NULLIF(current_setting('app.user_id', true), '')::uuid
                  AND account.role = 'admin' AND account.is_active
                  AND current_setting('app.role', true) = 'admin'
            ) THEN
                RAISE EXCEPTION 'Admin access required' USING ERRCODE = 'P0223';
            END IF;
            RETURN QUERY
                SELECT person.id, COALESCE(NULLIF(btrim(person.display_name), ''), 'Support agent')
                FROM public.users AS person
                WHERE person.role = 'agent' AND person.is_active
                ORDER BY lower(person.display_name), person.id;
        END;
        $$
    """)
    op.execute("""
        CREATE FUNCTION public.admin_assign_ticket(p_ticket uuid, p_version integer, p_agent uuid)
        RETURNS uuid
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
        DECLARE
            actor uuid;
            parent public.tickets%ROWTYPE;
            next_name text;
            previous_name text;
            updated_id uuid;
            previous_scope text := current_setting('app.assignment_parent', true);
        BEGIN
            IF p_ticket IS NULL OR p_version IS NULL OR p_version < 1 OR p_agent IS NULL THEN
                RAISE EXCEPTION 'Invalid assignment' USING ERRCODE = '22023';
            END IF;
            -- Lock the two account rows against concurrent changes to active
            -- status or role. Caller identity is verified independently of GUCs.
            SELECT account.id INTO actor FROM public.users AS account
            WHERE account.id = NULLIF(current_setting('app.user_id', true), '')::uuid
                AND account.role = 'admin' AND account.is_active
                AND current_setting('app.role', true) = 'admin'
            FOR SHARE;
            IF NOT FOUND THEN
                RAISE EXCEPTION 'Admin access required' USING ERRCODE = 'P0223';
            END IF;

            PERFORM set_config('app.assignment_parent', p_ticket::text, true);
            -- First identify a visible ticket, including closed ones. The
            -- update policy only permits working rows to be locked for writing.
            SELECT ticket.* INTO parent FROM public.tickets AS ticket
            WHERE ticket.id = p_ticket AND ticket.deleted_at IS NULL;
            IF NOT FOUND THEN
                RAISE EXCEPTION 'Ticket unavailable' USING ERRCODE = 'P0221';
            END IF;
            IF parent.status NOT IN ('open', 'in_progress') THEN
                RAISE EXCEPTION 'Closed ticket is read-only' USING ERRCODE = 'P0224';
            END IF;
            SELECT ticket.* INTO parent FROM public.tickets AS ticket
            WHERE ticket.id = p_ticket AND ticket.deleted_at IS NULL
                AND ticket.status IN ('open', 'in_progress')
            FOR UPDATE;
            IF NOT FOUND OR parent.version <> p_version THEN
                RAISE EXCEPTION 'Ticket changed' USING ERRCODE = 'P0224';
            END IF;

            SELECT COALESCE(NULLIF(btrim(person.display_name), ''), 'Support agent')
            INTO next_name FROM public.users AS person
            WHERE person.id = p_agent AND person.role = 'agent' AND person.is_active
            FOR SHARE;
            IF NOT FOUND THEN
                RAISE EXCEPTION 'Choose an active support agent' USING ERRCODE = 'P0222';
            END IF;

            IF parent.assignee_id IS DISTINCT FROM p_agent THEN
                SELECT COALESCE(NULLIF(btrim(person.display_name), ''), 'Support agent')
                INTO previous_name FROM public.users AS person WHERE person.id = parent.assignee_id;

                UPDATE public.tickets AS ticket
                SET assignee_id = p_agent, version = ticket.version + 1,
                    updated_at = statement_timestamp()
                WHERE ticket.id = p_ticket AND ticket.version = p_version
                    AND ticket.status IN ('open', 'in_progress') AND ticket.deleted_at IS NULL
                RETURNING ticket.id INTO updated_id;
                IF NOT FOUND THEN
                    RAISE EXCEPTION 'Ticket changed' USING ERRCODE = 'P0224';
                END IF;

                INSERT INTO public.audit_log (actor_id, ticket_id, action, changed_fields)
                VALUES (actor, p_ticket,
                    CASE WHEN parent.assignee_id IS NULL THEN 'ticket_assigned' ELSE 'ticket_reassigned' END,
                    jsonb_build_object(
                        'assignee_id', jsonb_build_object('from', parent.assignee_id, 'to', p_agent),
                        'assignee_name', jsonb_build_object('from', previous_name, 'to', next_name)
                    ));
            END IF;
            PERFORM set_config('app.assignment_parent', COALESCE(previous_scope, ''), true);
            RETURN p_ticket;
        END;
        $$
    """)
    op.execute("REVOKE EXECUTE ON FUNCTION public.list_assignment_agents() FROM PUBLIC")
    op.execute("REVOKE EXECUTE ON FUNCTION public.admin_assign_ticket(uuid, integer, uuid) FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION public.list_assignment_agents() TO helpdesk_app")
    op.execute("GRANT EXECUTE ON FUNCTION public.admin_assign_ticket(uuid, integer, uuid) TO helpdesk_app")


def downgrade() -> None:
    op.execute("DROP FUNCTION public.admin_assign_ticket(uuid, integer, uuid)")
    op.execute("DROP FUNCTION public.list_assignment_agents()")
    op.execute("DROP POLICY assignment_audit_insert ON public.audit_log")
    op.execute("DROP POLICY assignment_parent_update ON public.tickets")
    op.execute("DROP POLICY assignment_parent_read ON public.tickets")
