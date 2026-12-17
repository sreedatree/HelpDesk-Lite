"""Create the five core HelpDesk Lite tables."""

from alembic import op
import sqlalchemy as sa

revision = "0001_ticket_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("entra_oid", sa.Uuid(), nullable=False),
        sa.Column("display_name", sa.Text(), nullable=False),
        sa.Column("verified_email", sa.Text()),
        sa.Column("role", sa.Text(), nullable=False, server_default="requester"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.UniqueConstraint("tenant_id", "entra_oid", name="uq_users_identity"),
        sa.CheckConstraint("role IN ('requester', 'agent', 'admin')", name="ck_users_role"),
    )
    op.create_table(
        "teams",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.Text(), nullable=False, unique=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.create_table(
        "team_members",
        sa.Column("team_id", sa.Uuid(), sa.ForeignKey("teams.id"), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id"), primary_key=True),
    )
    op.create_table(
        "categories",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.Text(), nullable=False, unique=True),
        sa.Column("team_id", sa.Uuid(), sa.ForeignKey("teams.id"), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.create_table(
        "tickets",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("requester_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("assignee_id", sa.Uuid(), sa.ForeignKey("users.id")),
        sa.Column("category_id", sa.Uuid(), sa.ForeignKey("categories.id"), nullable=False),
        sa.Column("team_id", sa.Uuid(), sa.ForeignKey("teams.id"), nullable=False),
        sa.Column("follow_up_of_id", sa.Uuid(), sa.ForeignKey("tickets.id")),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("impact", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False, server_default="open"),
        sa.Column("priority", sa.Text()),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("cycle_no", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("cycle_started_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("closed_at", sa.DateTime(timezone=True)),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
        sa.Column("sla_started_at", sa.DateTime(timezone=True)),
        sa.Column("due_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("requester_id", "request_id", name="uq_tickets_submission"),
        sa.CheckConstraint("char_length(btrim(title)) BETWEEN 1 AND 120", name="ck_tickets_title"),
        sa.CheckConstraint("char_length(btrim(description)) BETWEEN 1 AND 5000", name="ck_tickets_description"),
        sa.CheckConstraint("impact IN ('minor', 'workaround', 'blocked')", name="ck_tickets_impact"),
        sa.CheckConstraint("status IN ('open', 'in_progress', 'closed')", name="ck_tickets_status"),
        sa.CheckConstraint("priority IN ('low', 'normal', 'high')", name="ck_tickets_priority"),
        sa.CheckConstraint("status <> 'in_progress' OR assignee_id IS NOT NULL", name="ck_tickets_assignment"),
        sa.CheckConstraint("(status = 'closed') = (closed_at IS NOT NULL)", name="ck_tickets_closed_at"),
        sa.CheckConstraint("version > 0 AND cycle_no > 0", name="ck_tickets_counters"),
        sa.CheckConstraint("follow_up_of_id <> id", name="ck_tickets_no_self_link"),
        sa.CheckConstraint(
            "(sla_started_at IS NULL AND due_at IS NULL) OR "
            "(sla_started_at IS NOT NULL AND due_at IS NOT NULL AND due_at > sla_started_at)",
            name="ck_tickets_sla",
        ),
    )
    op.create_index("ix_team_members_user_team", "team_members", ["user_id", "team_id"])
    for scope_column in ("requester_id", "team_id", "assignee_id"):
        op.create_index(
            f"ix_tickets_active_{scope_column}",
            "tickets",
            [scope_column, "updated_at", "id"],
            postgresql_where=sa.text("deleted_at IS NULL"),
        )


def downgrade() -> None:
    for table in ("tickets", "categories", "team_members", "teams", "users"):
        op.drop_table(table)
