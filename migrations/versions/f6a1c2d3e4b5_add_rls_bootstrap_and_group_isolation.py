"""Add constrained authentication bootstrap and missing group RLS policies.

Revision ID: f6a1c2d3e4b5
Revises: e4f5a6b7c8d9
Create Date: 2026-12-27

This migration is prepared for reviewed staging use only. It must not be
executed against production without separate approval.
"""
from typing import Sequence, Union

from alembic import op


revision: str = "f6a1c2d3e4b5"
down_revision: Union[str, None] = "e4f5a6b7c8d9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, None] = None


def _create_policy_if_missing(
    table_name: str,
    policy_name: str,
    command: str,
    definition: str,
) -> None:
    commands = (
        "'ALL', 'SELECT', 'INSERT', 'UPDATE', 'DELETE'"
        if command == "ALL"
        else f"'ALL', '{command}'"
    )
    op.execute(
        f"""
        DO $migration$
        BEGIN
            IF NOT EXISTS (
                SELECT 1
                FROM pg_catalog.pg_policies
                WHERE schemaname = 'public'
                  AND tablename = '{table_name}'
                  AND (
                    policyname = '{policy_name}'
                    OR (
                        cmd IN ({commands})
                        AND roles && ARRAY[
                            'twiggy_app'::name, 'public'::name
                        ]
                    )
                  )
            ) THEN
                EXECUTE $policy${definition}$policy$;
            END IF;
        END
        $migration$;
        """
    )


def upgrade() -> None:
    op.execute(
        """
        DO $role$
        BEGIN
            IF NOT EXISTS (
                SELECT 1
                FROM pg_catalog.pg_roles
                WHERE rolname = 'twiggy_app'
                  AND NOT rolsuper
                  AND NOT rolbypassrls
            ) THEN
                RAISE EXCEPTION
                    'twiggy_app must exist and must not bypass RLS';
            END IF;

            IF EXISTS (
                SELECT 1
                FROM pg_catalog.pg_class AS c
                JOIN pg_catalog.pg_namespace AS n ON n.oid = c.relnamespace
                WHERE n.nspname = 'public'
                  AND c.relname IN (
                    'users', 'user_profiles', 'api_tokens', 'carts',
                    'cart_items', 'cart_snapshots', 'order_previews',
                    'orders', 'order_audits', 'restaurants', 'dishes',
                    'group_orders', 'group_participants',
                    'group_contributions', 'preference_memory'
                  )
                  AND c.relkind IN ('r', 'p')
                  AND c.relowner = 'twiggy_app'::regrole
            ) THEN
                RAISE EXCEPTION
                    'twiggy_app must not own an RLS-protected table';
            END IF;

            IF to_regprocedure(
                'public.auth_signup(text,text,text,boolean)'
            ) IS NOT NULL
            OR to_regprocedure('public.auth_login_lookup(text)') IS NOT NULL
            OR to_regprocedure('public.auth_bearer_lookup(text)') IS NOT NULL
            OR to_regprocedure('public.join_group_by_invite(text,text)') IS NOT NULL
            OR to_regprocedure(
                'public.current_user_is_group_participant(text)'
            ) IS NOT NULL
            OR to_regprocedure(
                'public.current_user_is_group_host(text)'
            ) IS NOT NULL THEN
                RAISE EXCEPTION
                    'An RLS bootstrap function already exists; inspect it before migration';
            END IF;

            IF EXISTS (
                SELECT 1 FROM pg_catalog.pg_roles
                WHERE rolname = 'twiggy_auth_owner'
            ) THEN
                RAISE EXCEPTION
                    'twiggy_auth_owner already exists; inspect role attributes and grants before migration';
            END IF;
            EXECUTE
                'CREATE ROLE twiggy_auth_owner NOLOGIN NOINHERIT BYPASSRLS';
        END
        $role$;
        """
    )
    op.execute("GRANT USAGE, CREATE ON SCHEMA public TO twiggy_auth_owner")
    op.execute(
        "GRANT SELECT, INSERT ON public.users TO twiggy_auth_owner"
    )
    op.execute("GRANT INSERT ON public.user_profiles TO twiggy_auth_owner")
    op.execute("GRANT SELECT ON public.api_tokens TO twiggy_auth_owner")
    op.execute(
        "GRANT SELECT ON public.group_orders, public.group_participants "
        "TO twiggy_auth_owner"
    )
    op.execute(
        "GRANT INSERT ON public.group_participants TO twiggy_auth_owner"
    )

    op.execute(
        """
        CREATE FUNCTION public.auth_signup(
            p_user_id text,
            p_email text,
            p_password_hash text,
            p_is_eval boolean DEFAULT false
        )
        RETURNS TABLE(
            user_id text,
            email text,
            is_eval boolean,
            created_at timestamp without time zone
        )
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, public
        SET row_security = off
        AS $function$
        DECLARE
            v_created_at timestamp without time zone :=
                clock_timestamp() AT TIME ZONE 'UTC';
        BEGIN
            IF p_user_id IS NULL OR length(p_user_id) = 0 THEN
                RAISE EXCEPTION 'user_id is required';
            END IF;
            IF p_email IS NULL OR length(trim(p_email)) = 0 THEN
                RAISE EXCEPTION 'email is required';
            END IF;
            IF p_password_hash IS NULL OR length(p_password_hash) = 0 THEN
                RAISE EXCEPTION 'password_hash is required';
            END IF;

            INSERT INTO public.users (
                id, email, password_hash, is_eval, created_at
            )
            VALUES (
                p_user_id,
                lower(trim(p_email)),
                p_password_hash,
                coalesce(p_is_eval, false),
                v_created_at
            );

            INSERT INTO public.user_profiles (
                user_id, diet, allergens, city, budget_paise, version
            )
            VALUES (
                p_user_id,
                'veg',
                '[]'::json,
                '',
                50000,
                1
            );

            RETURN QUERY
            SELECT u.id, u.email, u.is_eval, u.created_at
            FROM public.users AS u
            WHERE u.id = p_user_id;
        EXCEPTION
            WHEN unique_violation THEN
                RAISE EXCEPTION 'Email already registered'
                    USING ERRCODE = '23505';
        END;
        $function$;
        """
    )
    op.execute(
        """
        CREATE FUNCTION public.auth_login_lookup(p_email text)
        RETURNS TABLE(user_id text, password_hash text, is_eval boolean)
        LANGUAGE sql
        SECURITY DEFINER
        SET search_path = pg_catalog, public
        SET row_security = off
        AS $function$
            SELECT u.id, u.password_hash, u.is_eval
            FROM public.users AS u
            WHERE u.email = lower(trim(p_email))
            LIMIT 1;
        $function$;
        """
    )
    op.execute(
        """
        CREATE FUNCTION public.auth_bearer_lookup(p_token_hash text)
        RETURNS TABLE(
            user_id text,
            api_token_id text,
            requires_approval boolean,
            expires_at timestamp without time zone,
            revoked_at timestamp without time zone
        )
        LANGUAGE sql
        SECURITY DEFINER
        SET search_path = pg_catalog, public
        SET row_security = off
        AS $function$
            SELECT t.user_id, t.id, t.requires_approval,
                   t.expires_at, t.revoked_at
            FROM public.api_tokens AS t
            WHERE t.token_hash = p_token_hash
            LIMIT 1;
        $function$;
        """
    )
    op.execute(
        """
        CREATE FUNCTION public.join_group_by_invite(
            p_invite_token text,
            p_participant_id text
        )
        RETURNS text
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, public
        SET row_security = off
        AS $function$
        DECLARE
            v_user_id text :=
                nullif(current_setting('app.current_user_id', true), '');
            v_group_id text;
        BEGIN
            IF v_user_id IS NULL OR p_participant_id IS NULL
               OR length(p_participant_id) = 0 THEN
                RETURN NULL;
            END IF;

            SELECT g.id INTO v_group_id
            FROM public.group_orders AS g
            WHERE g.invite_token = p_invite_token
              AND g.status = 'OPEN'
              AND g.expires_at > (clock_timestamp() AT TIME ZONE 'UTC')
            LIMIT 1;

            IF v_group_id IS NULL THEN
                RETURN NULL;
            END IF;

            INSERT INTO public.group_participants (
                id, group_id, user_id, joined_at
            )
            VALUES (
                p_participant_id,
                v_group_id,
                v_user_id,
                clock_timestamp() AT TIME ZONE 'UTC'
            )
            ON CONFLICT (group_id, user_id) DO NOTHING;

            RETURN v_group_id;
        END;
        $function$;
        """
    )
    op.execute(
        """
        CREATE FUNCTION public.current_user_is_group_participant(p_group_id text)
        RETURNS boolean
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = pg_catalog, public
        SET row_security = off
        AS $function$
            SELECT EXISTS (
                SELECT 1
                FROM public.group_participants AS gp
                WHERE gp.group_id = p_group_id
                  AND gp.user_id =
                      nullif(current_setting('app.current_user_id', true), '')
            );
        $function$;
        """
    )
    op.execute(
        """
        CREATE FUNCTION public.current_user_is_group_host(p_group_id text)
        RETURNS boolean
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = pg_catalog, public
        SET row_security = off
        AS $function$
            SELECT EXISTS (
                SELECT 1
                FROM public.group_orders AS g
                WHERE g.id = p_group_id
                  AND g.host_user_id =
                      nullif(current_setting('app.current_user_id', true), '')
            );
        $function$;
        """
    )

    functions = (
        "public.auth_signup(text, text, text, boolean)",
        "public.auth_login_lookup(text)",
        "public.auth_bearer_lookup(text)",
        "public.join_group_by_invite(text, text)",
        "public.current_user_is_group_participant(text)",
        "public.current_user_is_group_host(text)",
    )
    for qualified_signature in functions:
        op.execute(
            f"ALTER FUNCTION {qualified_signature} OWNER TO twiggy_auth_owner"
        )
        op.execute(f"REVOKE ALL ON FUNCTION {qualified_signature} FROM PUBLIC")
        op.execute(
            f"GRANT EXECUTE ON FUNCTION {qualified_signature} TO twiggy_app"
        )

    op.execute("REVOKE CREATE ON SCHEMA public FROM twiggy_auth_owner")
    op.execute("GRANT USAGE ON SCHEMA public TO twiggy_app")
    op.execute("GRANT SELECT, INSERT, UPDATE ON public.group_orders TO twiggy_app")
    op.execute(
        "GRANT SELECT, INSERT, DELETE ON public.group_participants TO twiggy_app"
    )
    op.execute(
        "GRANT SELECT, INSERT, UPDATE, DELETE "
        "ON public.group_contributions TO twiggy_app"
    )
    op.execute(
        "GRANT SELECT, INSERT, UPDATE, DELETE "
        "ON public.preference_memory TO twiggy_app"
    )

    for table_name in (
        "users",
        "user_profiles",
        "api_tokens",
        "carts",
        "cart_items",
        "cart_snapshots",
        "order_previews",
        "orders",
        "order_audits",
        "restaurants",
        "dishes",
        "group_orders",
        "group_participants",
        "group_contributions",
        "preference_memory",
    ):
        op.execute(
            f"ALTER TABLE public.{table_name} ENABLE ROW LEVEL SECURITY"
        )

    _create_policy_if_missing(
        "group_orders",
        "group_orders_participant_select",
        "SELECT",
        """CREATE POLICY group_orders_participant_select
        ON public.group_orders FOR SELECT TO twiggy_app
        USING (
            host_user_id = current_setting('app.current_user_id', true)
            OR public.current_user_is_group_participant(id)
        )""",
    )
    _create_policy_if_missing(
        "group_orders",
        "group_orders_host_insert",
        "INSERT",
        """CREATE POLICY group_orders_host_insert
        ON public.group_orders FOR INSERT TO twiggy_app
        WITH CHECK (
            host_user_id = current_setting('app.current_user_id', true)
        )""",
    )
    _create_policy_if_missing(
        "group_orders",
        "group_orders_host_update",
        "UPDATE",
        """CREATE POLICY group_orders_host_update
        ON public.group_orders FOR UPDATE TO twiggy_app
        USING (host_user_id = current_setting('app.current_user_id', true))
        WITH CHECK (host_user_id = current_setting('app.current_user_id', true))""",
    )
    _create_policy_if_missing(
        "group_participants",
        "group_participants_visible",
        "SELECT",
        """CREATE POLICY group_participants_visible
        ON public.group_participants FOR SELECT TO twiggy_app
        USING (
            user_id = current_setting('app.current_user_id', true)
            OR public.current_user_is_group_host(group_id)
            OR public.current_user_is_group_participant(group_id)
        )""",
    )
    _create_policy_if_missing(
        "group_participants",
        "group_participants_host_insert",
        "INSERT",
        """CREATE POLICY group_participants_host_insert
        ON public.group_participants FOR INSERT TO twiggy_app
        WITH CHECK (
            user_id = current_setting('app.current_user_id', true)
            AND public.current_user_is_group_host(group_id)
        )""",
    )
    _create_policy_if_missing(
        "group_participants",
        "group_participants_leave",
        "DELETE",
        """CREATE POLICY group_participants_leave
        ON public.group_participants FOR DELETE TO twiggy_app
        USING (user_id = current_setting('app.current_user_id', true))""",
    )
    _create_policy_if_missing(
        "group_contributions",
        "group_contributions_visible",
        "SELECT",
        """CREATE POLICY group_contributions_visible
        ON public.group_contributions FOR SELECT TO twiggy_app
        USING (
            participant_user_id = current_setting('app.current_user_id', true)
            OR public.current_user_is_group_participant(group_id)
        )""",
    )
    _create_policy_if_missing(
        "group_contributions",
        "group_contributions_self_insert",
        "INSERT",
        """CREATE POLICY group_contributions_self_insert
        ON public.group_contributions FOR INSERT TO twiggy_app
        WITH CHECK (
            participant_user_id = current_setting('app.current_user_id', true)
            AND public.current_user_is_group_participant(group_id)
        )""",
    )
    _create_policy_if_missing(
        "group_contributions",
        "group_contributions_self_update",
        "UPDATE",
        """CREATE POLICY group_contributions_self_update
        ON public.group_contributions FOR UPDATE TO twiggy_app
        USING (
            participant_user_id = current_setting('app.current_user_id', true)
            AND public.current_user_is_group_participant(group_id)
        )
        WITH CHECK (
            participant_user_id = current_setting('app.current_user_id', true)
            AND public.current_user_is_group_participant(group_id)
        )""",
    )
    _create_policy_if_missing(
        "group_contributions",
        "group_contributions_self_delete",
        "DELETE",
        """CREATE POLICY group_contributions_self_delete
        ON public.group_contributions FOR DELETE TO twiggy_app
        USING (
            participant_user_id = current_setting('app.current_user_id', true)
            AND public.current_user_is_group_participant(group_id)
        )""",
    )
    _create_policy_if_missing(
        "preference_memory",
        "preference_memory_self",
        "ALL",
        """CREATE POLICY preference_memory_self
        ON public.preference_memory FOR ALL TO twiggy_app
        USING (user_id = current_setting('app.current_user_id', true))
        WITH CHECK (user_id = current_setting('app.current_user_id', true))""",
    )


def downgrade() -> None:
    raise RuntimeError(
        "This additive RLS migration is not automatically reversible. "
        "Do not disable RLS or drop policies during rollback; use a reviewed "
        "forward repair after inspecting the target database."
    )
