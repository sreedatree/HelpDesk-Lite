"""Owner-only, auditable first administrator setup for Entra development."""
from alembic import op

revision = "0027_first_admin_bootstrap"
down_revision = "0026_entra_account_mapping"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # A database operator is not an application account. Do not attribute this
    # change to the newly promoted user or manufacture a fictional actor.
    op.execute("ALTER TABLE public.account_audit_log ALTER COLUMN actor_id DROP NOT NULL")
    op.execute("""
        ALTER TABLE public.account_audit_log ADD CONSTRAINT ck_account_audit_bootstrap_actor
        CHECK (actor_id IS NOT NULL OR (
            actor_name = 'Database owner bootstrap'
            AND changed_fields = '{"role":{"from":"requester","to":"admin"}}'::jsonb
        ))
    """)
    op.execute("""
        CREATE UNIQUE INDEX ix_account_audit_one_bootstrap
        ON public.account_audit_log ((1)) WHERE actor_id IS NULL
    """)
    op.execute("""
        CREATE FUNCTION public.bootstrap_first_entra_admin(p_tenant uuid, p_oid uuid)
        RETURNS TABLE(id uuid, name text, role text, is_active boolean, version integer)
        LANGUAGE plpgsql SECURITY INVOKER SET search_path = pg_catalog AS $$
        DECLARE target public.users%ROWTYPE;
        BEGIN
            IF current_database() <> 'helpdesk_entra_dev'
                OR current_user <> 'helpdesk_owner' OR session_user <> 'helpdesk_owner'
                OR current_setting('transaction_isolation') <> 'read committed' THEN
                RAISE EXCEPTION 'Run as the local Entra database owner at read committed'
                    USING ERRCODE = '42501';
            END IF;
            IF p_tenant IS NULL OR p_oid IS NULL OR p_tenant = '00000000-0000-0000-0000-000000000000'::uuid
                OR p_oid = '00000000-0000-0000-0000-000000000000'::uuid THEN
                RAISE EXCEPTION 'Explicit nonzero identity required' USING ERRCODE = '22023';
            END IF;
            -- Serialize with verified identity provisioning and admin writes.
            PERFORM pg_advisory_xact_lock(74622301);
            IF EXISTS (SELECT 1 FROM public.users u WHERE u.tenant_id <> p_tenant) THEN
                RAISE EXCEPTION 'Identity database contains a different tenant' USING ERRCODE = 'P0261';
            END IF;
            IF EXISTS (SELECT 1 FROM public.users u WHERE u.role = 'admin')
                OR EXISTS (SELECT 1 FROM public.account_audit_log a WHERE a.actor_id IS NULL) THEN
                RAISE EXCEPTION 'First administrator setup is closed' USING ERRCODE = 'P0271';
            END IF;
            SELECT u.* INTO target FROM public.users u
                WHERE u.tenant_id = p_tenant AND u.entra_oid = p_oid FOR UPDATE;
            IF NOT FOUND OR target.role <> 'requester' OR NOT target.is_active THEN
                RAISE EXCEPTION 'An existing active requester is required' USING ERRCODE = 'P0272';
            END IF;
            UPDATE public.users u SET role = 'admin', account_version = u.account_version + 1
                WHERE u.id = target.id RETURNING u.* INTO target;
            INSERT INTO public.account_audit_log
                (actor_id, actor_name, target_id, target_name, changed_fields)
                VALUES (NULL, 'Database owner bootstrap', target.id, target.display_name,
                        '{"role":{"from":"requester","to":"admin"}}'::jsonb);
            RETURN QUERY SELECT target.id, target.display_name, target.role, target.is_active, target.account_version;
        END;
        $$
    """)
    op.execute("REVOKE ALL ON FUNCTION public.bootstrap_first_entra_admin(uuid, uuid) FROM PUBLIC, helpdesk_app")


def downgrade() -> None:
    # Refuse to erase or falsify the historical bootstrap actor.
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM public.account_audit_log WHERE actor_id IS NULL) THEN
                RAISE EXCEPTION 'Cannot downgrade after administrator bootstrap; preserve the audit record';
            END IF;
        END $$
    """)
    op.execute("DROP FUNCTION public.bootstrap_first_entra_admin(uuid, uuid)")
    op.execute("DROP INDEX public.ix_account_audit_one_bootstrap")
    op.execute("ALTER TABLE public.account_audit_log DROP CONSTRAINT ck_account_audit_bootstrap_actor")
    op.execute("ALTER TABLE public.account_audit_log ALTER COLUMN actor_id SET NOT NULL")
