"""Allow linked follow-ups to owned, closed tickets after seven days."""

from alembic import op

revision = "0010_linked_followups"
down_revision = "0009_ticket_reopen"
branch_labels = None
depends_on = None


def set_insert_policy(allow_followups: bool) -> None:
    ordinary_tickets_only = "" if allow_followups else "AND follow_up_of_id IS NULL"
    op.execute(f"""
        ALTER POLICY requester_create ON public.tickets
        WITH CHECK (
            current_setting('app.role', true) = 'requester'
            AND requester_id = NULLIF(current_setting('app.user_id', true), '')::uuid
            AND EXISTS (
                SELECT 1 FROM public.users AS account
                WHERE account.id = requester_id AND account.is_active AND account.role = 'requester'
            )
            AND status = 'open' AND assignee_id IS NULL AND priority IS NULL
            AND deleted_at IS NULL {ordinary_tickets_only}
            AND EXISTS (
                SELECT 1 FROM public.categories AS category
                JOIN public.teams AS team ON team.id = category.team_id
                WHERE category.id = tickets.category_id AND category.team_id = tickets.team_id
                  AND category.is_active AND team.is_active
            )
        )
    """)


def upgrade() -> None:
    op.execute("""
        CREATE FUNCTION public.check_ticket_followup() RETURNS trigger
        LANGUAGE plpgsql SET search_path = pg_catalog AS $$
        BEGIN
            PERFORM 1 FROM public.tickets AS original
            WHERE original.id = NEW.follow_up_of_id
              AND original.requester_id = NEW.requester_id
              AND original.status = 'closed' AND original.deleted_at IS NULL
              AND original.closed_at + interval '168 hours' <= clock_timestamp()
            FOR UPDATE;
            IF NOT FOUND THEN
                RAISE EXCEPTION 'Invalid ticket follow-up' USING ERRCODE = '23514';
            END IF;
            RETURN NEW;
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER check_ticket_followup BEFORE INSERT ON public.tickets
        FOR EACH ROW WHEN (CURRENT_USER = 'helpdesk_app' AND NEW.follow_up_of_id IS NOT NULL)
        EXECUTE FUNCTION public.check_ticket_followup()
    """)
    op.execute("GRANT INSERT (follow_up_of_id) ON public.tickets TO helpdesk_app")
    set_insert_policy(allow_followups=True)


def downgrade() -> None:
    set_insert_policy(allow_followups=False)
    op.execute("REVOKE INSERT (follow_up_of_id) ON public.tickets FROM helpdesk_app")
    op.execute("DROP TRIGGER check_ticket_followup ON public.tickets")
    op.execute("DROP FUNCTION public.check_ticket_followup()")
