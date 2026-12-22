"""Store public ticket evidence metadata with scoped, append-only access."""

from alembic import op

revision = "0021_ticket_attachments"
down_revision = "0020_internal_ticket_notes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE public.ticket_attachments (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            ticket_id uuid NOT NULL REFERENCES public.tickets(id),
            uploaded_by uuid NOT NULL REFERENCES public.users(id),
            uploader_name text NOT NULL,
            request_id uuid NOT NULL,
            file_name text NOT NULL CHECK (char_length(file_name) BETWEEN 1 AND 180),
            content_type text NOT NULL CHECK (content_type IN ('image/png', 'image/jpeg', 'application/pdf')),
            size_bytes bigint NOT NULL CHECK (size_bytes BETWEEN 1 AND 5242880),
            sha256 text NOT NULL CHECK (sha256 ~ '^[0-9a-f]{64}$'),
            created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            UNIQUE (ticket_id, uploaded_by, request_id)
        )
    """)
    op.execute("CREATE INDEX ix_ticket_attachments_recent ON public.ticket_attachments (ticket_id, created_at DESC, id DESC)")
    op.execute("ALTER TABLE public.ticket_attachments ENABLE ROW LEVEL SECURITY")
    op.execute("""
        GRANT SELECT (id, ticket_id, uploader_name, file_name, content_type, size_bytes, sha256, created_at)
        ON public.ticket_attachments TO helpdesk_app
    """)
    op.execute("""
        CREATE POLICY attachment_read ON public.ticket_attachments FOR SELECT TO helpdesk_app
        USING (
            EXISTS (
                SELECT 1 FROM public.users AS account
                WHERE account.id = NULLIF(current_setting('app.user_id', true), '')::uuid
                  AND account.role = current_setting('app.role', true) AND account.is_active
            )
            AND EXISTS (
                SELECT 1 FROM public.tickets AS ticket
                WHERE ticket.id = ticket_attachments.ticket_id AND ticket.deleted_at IS NULL
            )
        )
    """)
    # Reuse the explicit parent-lock and membership policies from 0019.
    op.execute("""
        CREATE FUNCTION public.add_ticket_attachment(
            p_ticket uuid, p_request uuid, p_name text, p_type text, p_size bigint, p_sha text
        )
        RETURNS TABLE(id uuid, uploader_name text, file_name text, content_type text,
                      size_bytes bigint, created_at timestamptz, created boolean)
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
        DECLARE
            actor public.users%ROWTYPE;
            saved public.ticket_attachments%ROWTYPE;
            parent_status text;
            previous_parent text := current_setting('app.comment_parent', true);
            is_created boolean := false;
        BEGIN
            IF p_ticket IS NULL OR p_request IS NULL OR p_name IS NULL OR p_type IS NULL
                OR p_size IS NULL OR p_sha IS NULL OR char_length(p_name) NOT BETWEEN 1 AND 180
                OR p_name ~ '[[:cntrl:]/]' OR strpos(p_name, chr(92)) > 0
                OR p_type NOT IN ('image/png', 'image/jpeg', 'application/pdf')
                OR p_size NOT BETWEEN 1 AND 5242880 OR p_sha !~ '^[0-9a-f]{64}$' THEN
                RAISE EXCEPTION 'Invalid attachment metadata' USING ERRCODE = '22023';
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

            SELECT attachment.* INTO saved FROM public.ticket_attachments AS attachment
            WHERE attachment.ticket_id = p_ticket AND attachment.uploaded_by = actor.id
              AND attachment.request_id = p_request;
            IF FOUND THEN
                IF (saved.file_name, saved.content_type, saved.size_bytes, saved.sha256)
                    IS DISTINCT FROM (p_name, p_type, p_size, p_sha) THEN
                    RAISE EXCEPTION 'Attachment request already used' USING ERRCODE = 'P0192';
                END IF;
            ELSE
                IF parent_status NOT IN ('open', 'in_progress') THEN
                    RAISE EXCEPTION 'Closed ticket is read-only' USING ERRCODE = 'P0194';
                END IF;
                INSERT INTO public.ticket_attachments
                    (ticket_id, uploaded_by, uploader_name, request_id, file_name, content_type, size_bytes, sha256)
                VALUES (p_ticket, actor.id, COALESCE(NULLIF(btrim(actor.display_name), ''), 'User'),
                        p_request, p_name, p_type, p_size, p_sha)
                RETURNING * INTO saved;
                is_created := true;
            END IF;
            RETURN QUERY SELECT saved.id, saved.uploader_name, saved.file_name, saved.content_type,
                                saved.size_bytes, saved.created_at, is_created;
        END;
        $$
    """)
    op.execute("REVOKE EXECUTE ON FUNCTION public.add_ticket_attachment(uuid, uuid, text, text, bigint, text) FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION public.add_ticket_attachment(uuid, uuid, text, text, bigint, text) TO helpdesk_app")


def downgrade() -> None:
    op.execute("DROP FUNCTION public.add_ticket_attachment(uuid, uuid, text, text, bigint, text)")
    op.drop_table("ticket_attachments", schema="public")
