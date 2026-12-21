"""Expose only display names of people on tickets visible to the caller."""

from alembic import op

revision = "0018_ticket_people_filters"
down_revision = "0017_team_filter_labels"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Keep users.account_lookup unchanged. A users policy referring back to
    # tickets would risk recursion with the existing ticket write policies.
    # FORCE RLS still applies to tickets and memberships for the function owner.
    op.execute("""
        CREATE POLICY people_filter_membership_read ON public.team_members
        FOR SELECT TO CURRENT_USER
        USING (
            current_setting('app.people_filter_scan', true) = 'on'
            AND current_setting('app.role', true) = 'agent'
            AND user_id = NULLIF(current_setting('app.user_id', true), '')::uuid
        )
    """)
    op.execute("""
        CREATE POLICY people_filter_ticket_read ON public.tickets
        FOR SELECT TO CURRENT_USER
        USING (
            current_setting('app.people_filter_scan', true) = 'on'
            AND NULLIF(current_setting('app.user_id', true), '') IS NOT NULL
            AND deleted_at IS NULL
            AND CASE current_setting('app.role', true)
                WHEN 'requester' THEN
                    requester_id = NULLIF(current_setting('app.user_id', true), '')::uuid
                WHEN 'agent' THEN
                    assignee_id = NULLIF(current_setting('app.user_id', true), '')::uuid
                    OR EXISTS (
                        SELECT 1 FROM public.team_members AS member
                        WHERE member.team_id = tickets.team_id
                          AND member.user_id = NULLIF(current_setting('app.user_id', true), '')::uuid
                    )
                WHEN 'admin' THEN TRUE
                ELSE FALSE
            END
        )
    """)
    # Verify the caller against the real account. Save and restore the scan
    # flags at runtime, like the deadline workers; CREATE FUNCTION SET on an
    # unregistered app.* parameter requires privileges our owner does not have.
    # Only id/name/kind are returned; no broad SELECT grant on users.
    op.execute("""
        CREATE FUNCTION public.list_ticket_people_options()
        RETURNS TABLE(id uuid, name text, kind text)
        LANGUAGE plpgsql SECURITY DEFINER
        SET search_path = pg_catalog
        AS $$
        DECLARE
            previous_people_scan text := current_setting('app.people_filter_scan', true);
            previous_deadline_scan text := current_setting('app.deadline_scan', true);
            previous_escalation_scan text := current_setting('app.escalation_scan', true);
        BEGIN
            PERFORM set_config('app.people_filter_scan', 'on', true);
            PERFORM set_config('app.deadline_scan', 'off', true);
            PERFORM set_config('app.escalation_scan', 'off', true);
            RETURN QUERY
            WITH caller AS (
                SELECT account.id, account.role
                FROM public.users AS account
                WHERE account.id = NULLIF(current_setting('app.user_id', true), '')::uuid
                  AND account.role = current_setting('app.role', true)
                  AND account.is_active
            ), visible AS (
                SELECT ticket.requester_id, ticket.assignee_id
                FROM public.tickets AS ticket
                CROSS JOIN caller
                WHERE ticket.deleted_at IS NULL
                  AND CASE caller.role
                      WHEN 'requester' THEN ticket.requester_id = caller.id
                      WHEN 'agent' THEN ticket.assignee_id = caller.id OR EXISTS (
                          SELECT 1 FROM public.team_members AS member
                          WHERE member.team_id = ticket.team_id AND member.user_id = caller.id
                      )
                      WHEN 'admin' THEN TRUE
                      ELSE FALSE
                  END
            )
            SELECT DISTINCT person.id, person.display_name AS name, 'requester'::text AS kind
            FROM visible
            JOIN public.users AS person ON person.id = visible.requester_id
            UNION ALL
            SELECT DISTINCT person.id, person.display_name AS name, 'assignee'::text AS kind
            FROM visible
            JOIN public.users AS person ON person.id = visible.assignee_id;
            PERFORM set_config('app.people_filter_scan', COALESCE(previous_people_scan, ''), true);
            PERFORM set_config('app.deadline_scan', COALESCE(previous_deadline_scan, ''), true);
            PERFORM set_config('app.escalation_scan', COALESCE(previous_escalation_scan, ''), true);
        END;
        $$
    """)
    op.execute("REVOKE EXECUTE ON FUNCTION public.list_ticket_people_options() FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION public.list_ticket_people_options() TO helpdesk_app")


def downgrade() -> None:
    op.execute("DROP FUNCTION public.list_ticket_people_options()")
    op.execute("DROP POLICY people_filter_ticket_read ON public.tickets")
    op.execute("DROP POLICY people_filter_membership_read ON public.team_members")
