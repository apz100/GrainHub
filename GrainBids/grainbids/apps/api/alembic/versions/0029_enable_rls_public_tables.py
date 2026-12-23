"""enable RLS on all public tables, revoke anon/authenticated

Revision ID: 0029
Revises: 0028
Create Date: 2026-12-22

Supabase security advisor (2026-12-20): rls_disabled_in_public.
The web ships the public anon key for Supabase Auth only; no client
reads tables via PostgREST. With RLS disabled, anyone holding that
key could read/edit/delete every public table through the Data API.

Fix: enable RLS on every public table with NO policies (deny-all for
anon/authenticated) and revoke their table/sequence grants. The API
and Alembic connect as the postgres role via the pooler, which owns
the tables and bypasses RLS, so application behaviour is unchanged.
Auth schema tables are untouched. Future tables: re-run pattern or
add RLS in their creating migration (advisor will flag otherwise).
"""

from __future__ import annotations

from alembic import op

revision = "0029"
down_revision = "0028"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    op.execute(
        """
        DO $$
        DECLARE t record;
        BEGIN
          FOR t IN
            SELECT tablename FROM pg_tables WHERE schemaname = 'public'
          LOOP
            EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', t.tablename);
          END LOOP;
        END $$;
        """
    )
    # Belt and braces: even if RLS is later disabled on a table, the
    # Data API roles hold no grants on current tables/sequences.
    op.execute("REVOKE ALL ON ALL TABLES IN SCHEMA public FROM anon, authenticated")
    op.execute("REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM anon, authenticated")


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    op.execute(
        """
        DO $$
        DECLARE t record;
        BEGIN
          FOR t IN
            SELECT tablename FROM pg_tables WHERE schemaname = 'public'
          LOOP
            EXECUTE format('ALTER TABLE public.%I DISABLE ROW LEVEL SECURITY', t.tablename);
          END LOOP;
        END $$;
        """
    )
    op.execute("GRANT ALL ON ALL TABLES IN SCHEMA public TO anon, authenticated")
    op.execute("GRANT ALL ON ALL SEQUENCES IN SCHEMA public TO anon, authenticated")
