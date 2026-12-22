"""Add append-only staff-only notes, isolated from public replies."""

from alembic import op

revision = "0020_internal_ticket_notes"
down_revision = "0019_public_ticket_comments"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE public.ticket_internal_notes (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            ticket_id uuid NOT NULL REFERENCES public.tickets(id),
            author_id uuid NOT NULL REFERENCES public.users(id),
            author_name text NOT NULL,
            author_role text NOT NULL CHECK (author_role IN ('agent', 'admin')),
            request_id uuid NOT NULL,
            body text NOT NULL CHECK (char_length(body) BETWEEN 1 AND 5000 AND body ~ '[^[:space:]]'),
            created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            UNIQUE (ticket_id, author_id, request_id)
        )
    """)
    op.execute("CREATE INDEX ix_ticket_internal_notes_recent ON public.ticket_internal_notes (ticket_id, created_at DESC, id DESC)")
    # Only the owner-controlled function writes; app has a narrow SELECT grant.
    op.execute("ALTER TABLE public.ticket_internal_notes ENABLE ROW LEVEL SECURITY")
    op.execute("""
        GRANT SELECT (id, ticket_id, author_name, author_role, body, created_at)
        ON public.ticket_internal_notes TO helpdesk_app
    """)
    op.execute("""
        CREATE POLICY internal_note_read ON public.ticket_internal_notes FOR SELECT TO helpdesk_app
        USING (
            EXISTS (
                SELECT 1 FROM public.users AS account
                WHERE account.id = NULLIF(current_setting('app.user_id', true), '')::uuid
                  AND account.role = current_setting('app.role', true) AND account.is_active
                  AND account.role IN ('agent', 'admin')
            )
            AND EXISTS (
                SELECT 1 FROM public.tickets AS ticket
                WHERE ticket.id = ticket_internal_notes.ticket_id AND ticket.deleted_at IS NULL
            )
        )
    """)
    # Reuse the narrowly scoped parent lock and membership policies from
    # migration 0019. The public reply table/function remain unchanged.
    op.execute("""
        CREATE FUNCTION public.add_internal_ticket_note(p_ticket uuid, p_request uuid, p_body text)
        RETURNS TABLE(id uuid, author_name text, author_role text, body text, created_at timestamptz, created boolean)
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
        DECLARE
            actor public.users%ROWTYPE;
            saved public.ticket_internal_notes%ROWTYPE;
            parent_status text;
            previous_parent text := current_setting('app.comment_parent', true);
            is_created boolean := false;
        BEGIN
            IF p_ticket IS NULL OR p_request IS NULL OR p_body IS NULL
                OR char_length(p_body) NOT BETWEEN 1 AND 5000 OR p_body !~ '[^[:space:]]' THEN
                RAISE EXCEPTION 'Invalid note' USING ERRCODE = '22023';
            END IF;
            SELECT account.* INTO actor FROM public.users AS account
            WHERE account.id = NULLIF(current_setting('app.user_id', true), '')::uuid
              AND account.role = current_setting('app.role', true) AND account.is_active
                  AND account.role IN ('agent', 'admin');
            IF NOT FOUND THEN
                RAISE EXCEPTION 'Staff account required' USING ERRCODE = 'P0193';
            END IF;

            PERFORM set_config('app.comment_parent', p_ticket::text, true);
            SELECT ticket.status INTO parent_status FROM public.tickets AS ticket
            WHERE ticket.id = p_ticket AND ticket.deleted_at IS NULL
              AND CASE actor.role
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

            -- The parent lock serializes notes with closing/reopening and
            -- concurrent retries; the retry key is local to author + ticket.
            SELECT comment.* INTO saved FROM public.ticket_internal_notes AS comment
            WHERE comment.ticket_id = p_ticket AND comment.author_id = actor.id
              AND comment.request_id = p_request;
            IF FOUND THEN
                IF saved.body <> p_body THEN
                    RAISE EXCEPTION 'Note request already used' USING ERRCODE = 'P0192';
                END IF;
            ELSE
                IF parent_status NOT IN ('open', 'in_progress') THEN
                    RAISE EXCEPTION 'Closed ticket is read-only' USING ERRCODE = 'P0194';
                END IF;
                INSERT INTO public.ticket_internal_notes (ticket_id, author_id, author_name, author_role, request_id, body)
                VALUES (p_ticket, actor.id, COALESCE(NULLIF(btrim(actor.display_name), ''), 'User'), actor.role, p_request, p_body)
                RETURNING * INTO saved;
                is_created := true;
            END IF;
            RETURN QUERY SELECT saved.id, saved.author_name, saved.author_role, saved.body, saved.created_at, is_created;
        END;
        $$
    """)
    op.execute("REVOKE EXECUTE ON FUNCTION public.add_internal_ticket_note(uuid, uuid, text) FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION public.add_internal_ticket_note(uuid, uuid, text) TO helpdesk_app")


def downgrade() -> None:
    op.execute("DROP FUNCTION public.add_internal_ticket_note(uuid, uuid, text)")
    op.drop_table("ticket_internal_notes", schema="public")
