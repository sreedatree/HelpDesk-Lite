"""Allow the application login to resolve one account by verified identity."""

from alembic import op

revision = "0003_account_read_rls"
down_revision = "0002_ticket_read_rls"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE public.users ENABLE ROW LEVEL SECURITY")
    # The schema owner retains access for migrations and local seeding.
    op.execute("""
        CREATE POLICY account_lookup ON public.users
        FOR SELECT TO helpdesk_app
        USING (id = NULLIF(current_setting('app.user_id', true), '')::uuid)
    """)
    op.execute("GRANT SELECT (id, role, is_active) ON public.users TO helpdesk_app")


def downgrade() -> None:
    op.execute("REVOKE SELECT (id, role, is_active) ON public.users FROM helpdesk_app")
    op.execute("DROP POLICY account_lookup ON public.users")
    op.execute("ALTER TABLE public.users DISABLE ROW LEVEL SECURITY")
