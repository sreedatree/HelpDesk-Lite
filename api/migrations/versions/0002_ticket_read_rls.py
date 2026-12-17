"""Limit ticket reads to the current requester's or agent's scope."""

from alembic import op

revision = "0002_ticket_read_rls"
down_revision = "0001_ticket_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE public.team_members ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.team_members FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.tickets ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.tickets FORCE ROW LEVEL SECURITY")

    op.execute("""
        CREATE POLICY own_membership ON public.team_members
        FOR SELECT TO helpdesk_app
        USING (
            current_setting('app.role', true) = 'agent'
            AND user_id = NULLIF(current_setting('app.user_id', true), '')::uuid
        )
    """)
    op.execute("""
        CREATE POLICY ticket_read ON public.tickets
        FOR SELECT TO helpdesk_app
        USING (
            NULLIF(current_setting('app.user_id', true), '') IS NOT NULL
            AND deleted_at IS NULL
            AND CASE current_setting('app.role', true)
                WHEN 'requester' THEN
                    requester_id = NULLIF(current_setting('app.user_id', true), '')::uuid
                WHEN 'agent' THEN
                    assignee_id = NULLIF(current_setting('app.user_id', true), '')::uuid
                    OR EXISTS (
                        SELECT 1
                        FROM public.team_members AS member
                        WHERE member.team_id = tickets.team_id
                          AND member.user_id = NULLIF(current_setting('app.user_id', true), '')::uuid
                    )
                WHEN 'admin' THEN TRUE
                ELSE FALSE
            END
        )
    """)
    op.execute("GRANT USAGE ON SCHEMA public TO helpdesk_app")
    op.execute("GRANT SELECT ON public.team_members, public.tickets TO helpdesk_app")


def downgrade() -> None:
    op.execute("REVOKE SELECT ON public.team_members, public.tickets FROM helpdesk_app")
    # The baseline database already exposes this schema through PUBLIC.
    # Remove only the direct grant added by this migration.
    op.execute("REVOKE USAGE ON SCHEMA public FROM helpdesk_app")
    op.execute("DROP POLICY ticket_read ON public.tickets")
    op.execute("DROP POLICY own_membership ON public.team_members")
    for table in ("tickets", "team_members"):
        op.execute(f"ALTER TABLE public.{table} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE public.{table} DISABLE ROW LEVEL SECURITY")
