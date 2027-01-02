"""Owner-only appearance preferences, separate from authentication."""
from alembic import op

revision = "0029_workspace_preferences"
down_revision = "0028_ticket_archive"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE public.workspace_preferences (
            user_id uuid PRIMARY KEY REFERENCES public.users(id) ON DELETE CASCADE,
            theme text NOT NULL DEFAULT 'system' CHECK (theme IN ('system', 'light', 'dark')),
            density text NOT NULL DEFAULT 'comfortable' CHECK (density IN ('comfortable', 'compact')),
            sidebar_collapsed boolean NOT NULL DEFAULT false
        )
    """)
    op.execute("ALTER TABLE public.workspace_preferences ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.workspace_preferences FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY own_workspace_preferences ON public.workspace_preferences
        FOR ALL TO helpdesk_app
        USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid)
        WITH CHECK (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid)
    """)
    op.execute("REVOKE ALL ON public.workspace_preferences FROM PUBLIC")
    op.execute("GRANT SELECT, INSERT ON public.workspace_preferences TO helpdesk_app")
    op.execute("GRANT UPDATE (theme, density, sidebar_collapsed) ON public.workspace_preferences TO helpdesk_app")


def downgrade() -> None:
    op.execute("DROP TABLE public.workspace_preferences")
