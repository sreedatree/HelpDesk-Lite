"""Let the application read category labels for the new ticket form."""

from alembic import op

revision = "0005_category_labels"
down_revision = "0004_ticket_create"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("GRANT SELECT (name) ON public.categories TO helpdesk_app")


def downgrade() -> None:
    op.execute("REVOKE SELECT (name) ON public.categories FROM helpdesk_app")
