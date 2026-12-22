"""Allow an active agent to claim an unassigned open ticket on their team."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB


revision = "0006_ticket_claim"
down_revision = "0005_category_labels"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "audit_log",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("actor_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("ticket_id", sa.Uuid(), sa.ForeignKey("tickets.id"), nullable=False),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("changed_fields", JSONB(), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.execute("GRANT UPDATE (assignee_id, version, updated_at) ON public.tickets TO helpdesk_app")
    op.execute("ALTER TABLE public.audit_log ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.audit_log FORCE ROW LEVEL SECURITY")
    op.execute("""
        GRANT INSERT (actor_id, ticket_id, action, changed_fields)
        ON public.audit_log TO helpdesk_app
    """)
    op.execute("""
        CREATE POLICY record_claim ON public.audit_log FOR INSERT TO helpdesk_app
        WITH CHECK (
            current_setting('app.role', true) = 'agent'
            AND actor_id = NULLIF(current_setting('app.user_id', true), '')::uuid
            AND action = 'ticket_claimed'
            AND EXISTS (
                SELECT 1 FROM public.tickets AS ticket
                WHERE ticket.id = audit_log.ticket_id AND ticket.assignee_id = audit_log.actor_id
            )
        )
    """)
    op.execute("""
        CREATE POLICY agent_claim ON public.tickets FOR UPDATE TO helpdesk_app
        USING (
            current_setting('app.role', true) = 'agent'
            AND deleted_at IS NULL AND status = 'open' AND assignee_id IS NULL
            AND EXISTS (
                SELECT 1 FROM public.team_members AS member
                JOIN public.users AS account ON account.id = member.user_id
                WHERE member.team_id = tickets.team_id
                  AND account.id = NULLIF(current_setting('app.user_id', true), '')::uuid
                  AND account.role = 'agent' AND account.is_active
            )
        )
        WITH CHECK (
            current_setting('app.role', true) = 'agent'
            AND deleted_at IS NULL AND status = 'open'
            AND assignee_id = NULLIF(current_setting('app.user_id', true), '')::uuid
            AND EXISTS (
                SELECT 1 FROM public.team_members AS member
                WHERE member.team_id = tickets.team_id AND member.user_id = tickets.assignee_id
            )
        )
    """)


def downgrade() -> None:
    op.execute("DROP POLICY agent_claim ON public.tickets")
    op.execute("REVOKE UPDATE (assignee_id, version, updated_at) ON public.tickets FROM helpdesk_app")
    op.drop_table("audit_log")
