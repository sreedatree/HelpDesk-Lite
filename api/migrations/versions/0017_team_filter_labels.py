"""Allow the restricted application role to read team display labels."""

from alembic import op

revision = "0017_team_filter_labels"
down_revision = "0016_admin_ticket_audit"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("GRANT SELECT (name) ON public.teams TO helpdesk_app")


def downgrade() -> None:
    op.execute("REVOKE SELECT (name) ON public.teams FROM helpdesk_app")
