"""Resolve verified Entra identities without granting direct user writes."""
from alembic import op

revision = "0026_entra_account_mapping"
down_revision = "0025_admin_category_management"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE FUNCTION public.resolve_entra_account(p_tenant uuid, p_oid uuid, p_name text)
        RETURNS TABLE(id uuid, role text, is_active boolean)
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
        BEGIN
            IF p_tenant IS NULL OR p_oid IS NULL OR p_name IS NULL
               OR length(btrim(p_name)) NOT BETWEEN 1 AND 120 OR p_name ~ '[[:cntrl:]]' THEN
                RAISE EXCEPTION 'Invalid identity' USING ERRCODE = '22023';
            END IF;
            PERFORM pg_advisory_xact_lock(74622301);
            IF EXISTS (SELECT 1 FROM public.users u WHERE u.tenant_id <> p_tenant) THEN
                RAISE EXCEPTION 'Identity database contains a different tenant' USING ERRCODE = 'P0261';
            END IF;
            INSERT INTO public.users(id, tenant_id, entra_oid, display_name, role, is_active)
            VALUES (gen_random_uuid(), p_tenant, p_oid, btrim(p_name), 'requester', true)
            ON CONFLICT (tenant_id, entra_oid) DO NOTHING;
            RETURN QUERY SELECT u.id, u.role, u.is_active FROM public.users u
                WHERE u.tenant_id = p_tenant AND u.entra_oid = p_oid;
        END;
        $$
    """)
    op.execute("REVOKE EXECUTE ON FUNCTION public.resolve_entra_account(uuid, uuid, text) FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION public.resolve_entra_account(uuid, uuid, text) TO helpdesk_app")


def downgrade() -> None:
    op.execute("DROP FUNCTION public.resolve_entra_account(uuid, uuid, text)")
