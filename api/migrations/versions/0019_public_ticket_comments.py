"""Add append-only public ticket replies with database-enforced scope."""

from alembic import op

revision = "0019_public_ticket_comments"
down_revision = "0018_ticket_people_filters"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE public.ticket_comments (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            ticket_id uuid NOT NULL REFERENCES public.tickets(id),
            author_id uuid NOT NULL REFERENCES public.users(id),
            author_name text NOT NULL,
            author_role text NOT NULL CHECK (author_role IN ('requester', 'agent', 'admin')),
            request_id uuid NOT NULL,
            body text NOT NULL CHECK (char_length(body) BETWEEN 1 AND 5000 AND body ~ '[^[:space:]]'),
            created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            UNIQUE (ticket_id, author_id, request_id)
        )
    """)
    op.execute("CREATE INDEX ix_ticket_comments_recent ON public.ticket_comments (ticket_id, created_at DESC, id DESC)")
    # Only the owner-controlled function writes; app has a narrow SELECT grant.
    op.execute("ALTER TABLE public.ticket_comments ENABLE ROW LEVEL SECURITY")
    op.execute("""
        GRANT SELECT (id, ticket_id, author_name, author_role, body, created_at)
        ON public.ticket_comments TO helpdesk_app
    """)
    op.execute("""
        CREATE POLICY public_comment_read ON public.ticket_comments FOR SELECT TO helpdesk_app
        USING (
            EXISTS (
                SELECT 1 FROM public.users AS account
                WHERE account.id = NULLIF(current_setting('app.user_id', true), '')::uuid
                  AND account.role = current_setting('app.role', true) AND account.is_active
            )
            AND EXISTS (
                SELECT 1 FROM public.tickets AS ticket
                WHERE ticket.id = ticket_comments.ticket_id AND ticket.deleted_at IS NULL
            )
        )
    """)
    # Tickets and memberships have FORCE RLS. Give only the function owner
    # a transaction-scoped path to lock exactly one parent, without an update
    # grant to the app or an owner policy permitting an actual row change.
    op.execute("""
        CREATE POLICY comment_parent_read ON public.tickets FOR SELECT TO CURRENT_USER
        USING (id = NULLIF(current_setting('app.comment_parent', true), '')::uuid AND deleted_at IS NULL)
    """)
    op.execute("""
        CREATE POLICY comment_parent_lock ON public.tickets FOR UPDATE TO CURRENT_USER
        USING (id = NULLIF(current_setting('app.comment_parent', true), '')::uuid AND deleted_at IS NULL)
        WITH CHECK (false)
    """)
    op.execute("""
        CREATE POLICY comment_membership_read ON public.team_members FOR SELECT TO CURRENT_USER
        USING (
            NULLIF(current_setting('app.comment_parent', true), '') IS NOT NULL
            AND current_setting('app.role', true) = 'agent'
            AND user_id = NULLIF(current_setting('app.user_id', true), '')::uuid
        )
    """)
    op.execute("""
        CREATE FUNCTION public.add_public_ticket_comment(p_ticket uuid, p_request uuid, p_body text)
        RETURNS TABLE(id uuid, author_name text, author_role text, body text, created_at timestamptz, created boolean)
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
        DECLARE
            actor public.users%ROWTYPE;
            saved public.ticket_comments%ROWTYPE;
            parent_status text;
            previous_parent text := current_setting('app.comment_parent', true);
            is_created boolean := false;
        BEGIN
            IF p_ticket IS NULL OR p_request IS NULL OR p_body IS NULL
                OR char_length(p_body) NOT BETWEEN 1 AND 5000 OR p_body !~ '[^[:space:]]' THEN
                RAISE EXCEPTION 'Invalid reply' USING ERRCODE = '22023';
            END IF;
            SELECT account.* INTO actor FROM public.users AS account
            WHERE account.id = NULLIF(current_setting('app.user_id', true), '')::uuid
              AND account.role = current_setting('app.role', true) AND account.is_active;
            IF NOT FOUND THEN
                RAISE EXCEPTION 'Account unavailable' USING ERRCODE = 'P0193';
            END IF;

            PERFORM set_config('app.comment_parent', p_ticket::text, true);
            SELECT ticket.status INTO parent_status FROM public.tickets AS ticket
            WHERE ticket.id = p_ticket AND ticket.deleted_at IS NULL
              AND CASE actor.role
                  WHEN 'requester' THEN ticket.requester_id = actor.id
                  WHEN 'agent' THEN ticket.assignee_id = actor.id OR EXISTS (
                      SELECT 1 FROM public.team_members AS member
                      WHERE member.team_id = ticket.team_id AND member.user_id = actor.id
                  )
                  WHEN 'admin' THEN TRUE
                  ELSE FALSE
              END
            FOR UPDATE;
            PERFORM set_config('app.comment_parent', COALESCE(previous_parent, ''), true);
            IF parent_status IS NULL THEN
                RAISE EXCEPTION 'Ticket unavailable' USING ERRCODE = 'P0191';
            END IF;

            -- The parent lock serializes replies with closing/reopening and
            -- concurrent retries; the retry key is local to author + ticket.
            SELECT comment.* INTO saved FROM public.ticket_comments AS comment
            WHERE comment.ticket_id = p_ticket AND comment.author_id = actor.id
              AND comment.request_id = p_request;
            IF FOUND THEN
                IF saved.body <> p_body THEN
                    RAISE EXCEPTION 'Reply request already used' USING ERRCODE = 'P0192';
                END IF;
            ELSE
                IF parent_status NOT IN ('open', 'in_progress') THEN
                    RAISE EXCEPTION 'Closed ticket is read-only' USING ERRCODE = 'P0194';
                END IF;
                INSERT INTO public.ticket_comments (ticket_id, author_id, author_name, author_role, request_id, body)
                VALUES (p_ticket, actor.id, COALESCE(NULLIF(btrim(actor.display_name), ''), 'User'), actor.role, p_request, p_body)
                RETURNING * INTO saved;
                is_created := true;
            END IF;
            RETURN QUERY SELECT saved.id, saved.author_name, saved.author_role, saved.body, saved.created_at, is_created;
        END;
        $$
    """)
    op.execute("REVOKE EXECUTE ON FUNCTION public.add_public_ticket_comment(uuid, uuid, text) FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION public.add_public_ticket_comment(uuid, uuid, text) TO helpdesk_app")


def downgrade() -> None:
    op.execute("DROP FUNCTION public.add_public_ticket_comment(uuid, uuid, text)")
    op.execute("DROP POLICY comment_membership_read ON public.team_members")
    op.execute("DROP POLICY comment_parent_lock ON public.tickets")
    op.execute("DROP POLICY comment_parent_read ON public.tickets")
    op.drop_table("ticket_comments", schema="public")
