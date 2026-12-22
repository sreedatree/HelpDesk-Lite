"""Allow requester ticket creation and preserve the original submission."""

from alembic import op

revision = "0004_ticket_create"
down_revision = "0003_account_read_rls"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE public.tickets ADD COLUMN original_submission jsonb")
    op.execute("ALTER TABLE public.tickets NO FORCE ROW LEVEL SECURITY")
    op.execute("""
        UPDATE public.tickets SET original_submission = jsonb_build_object(
            'title', title, 'description', description, 'category_id', category_id, 'impact', impact
        )
    """)
    op.execute("ALTER TABLE public.tickets FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.tickets ALTER COLUMN original_submission SET NOT NULL")
    op.execute("""
        CREATE FUNCTION public.capture_ticket_submission() RETURNS trigger
        LANGUAGE plpgsql SET search_path = pg_catalog AS $$
        BEGIN
            NEW.original_submission := jsonb_build_object(
                'title', NEW.title, 'description', NEW.description,
                'category_id', NEW.category_id, 'impact', NEW.impact
            );
            RETURN NEW;
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER capture_ticket_submission BEFORE INSERT ON public.tickets
        FOR EACH ROW EXECUTE FUNCTION public.capture_ticket_submission()
    """)
    op.execute("GRANT SELECT (id, team_id, is_active) ON public.categories TO helpdesk_app")
    op.execute("GRANT SELECT (id, is_active) ON public.teams TO helpdesk_app")
    op.execute("""
        GRANT INSERT (requester_id, category_id, team_id, request_id, title, description, impact)
        ON public.tickets TO helpdesk_app
    """)
    op.execute("""
        CREATE POLICY requester_create ON public.tickets FOR INSERT TO helpdesk_app
        WITH CHECK (
            current_setting('app.role', true) = 'requester'
            AND requester_id = NULLIF(current_setting('app.user_id', true), '')::uuid
            AND EXISTS (
                SELECT 1 FROM public.users AS account
                WHERE account.id = requester_id AND account.is_active AND account.role = 'requester'
            )
            AND status = 'open' AND assignee_id IS NULL AND priority IS NULL
            AND deleted_at IS NULL AND follow_up_of_id IS NULL
            AND EXISTS (
                SELECT 1 FROM public.categories AS category
                JOIN public.teams AS team ON team.id = category.team_id
                WHERE category.id = tickets.category_id AND category.team_id = tickets.team_id
                  AND category.is_active AND team.is_active
            )
        )
    """)


def downgrade() -> None:
    op.execute("DROP POLICY requester_create ON public.tickets")
    op.execute("""
        REVOKE INSERT (requester_id, category_id, team_id, request_id, title, description, impact)
        ON public.tickets FROM helpdesk_app
    """)
    op.execute("REVOKE SELECT (id, is_active) ON public.teams FROM helpdesk_app")
    op.execute("REVOKE SELECT (id, team_id, is_active) ON public.categories FROM helpdesk_app")
    op.execute("DROP TRIGGER capture_ticket_submission ON public.tickets")
    op.execute("DROP FUNCTION public.capture_ticket_submission()")
    op.execute("ALTER TABLE public.tickets DROP COLUMN original_submission")
