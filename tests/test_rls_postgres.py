"""PostgreSQL RLS integration tests for an explicitly configured test database."""
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker


@pytest.fixture(scope="module")
def rls_engine():
    database_url = os.getenv("RLS_TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("RLS_TEST_DATABASE_URL is not configured")
    if os.getenv("APP_ENV", "development").lower() == "production":
        pytest.fail("RLS integration tests must not run with APP_ENV=production")

    engine = create_engine(database_url, pool_size=4, max_overflow=0)
    with engine.connect() as connection:
        role = connection.execute(
            text(
                """
                SELECT current_user, rolbypassrls
                FROM pg_catalog.pg_roles
                WHERE rolname = current_user
                """
            )
        ).mappings().one()
        assert role["current_user"] == "twiggy_app"
        assert role["rolbypassrls"] is False

        auth_owner = connection.execute(
            text(
                """
                SELECT rolcanlogin, rolsuper, rolinherit, rolbypassrls
                FROM pg_catalog.pg_roles
                WHERE rolname = 'twiggy_auth_owner'
                """
            )
        ).mappings().one()
        assert auth_owner["rolcanlogin"] is False
        assert auth_owner["rolsuper"] is False
        assert auth_owner["rolinherit"] is False
        assert auth_owner["rolbypassrls"] is True

        functions = connection.execute(
            text(
                """
                SELECT p.proname, r.rolname AS owner_name, p.prosecdef,
                       p.proconfig,
                       has_function_privilege(
                           'twiggy_app', p.oid, 'EXECUTE'
                       ) AS app_can_execute,
                       EXISTS (
                           SELECT 1
                           FROM pg_catalog.aclexplode(
                               coalesce(
                                   p.proacl,
                                   pg_catalog.acldefault('f', p.proowner)
                               )
                           ) AS acl
                           WHERE acl.grantee = 0
                             AND acl.privilege_type = 'EXECUTE'
                       ) AS public_can_execute
                FROM pg_catalog.pg_proc AS p
                JOIN pg_catalog.pg_namespace AS n ON n.oid = p.pronamespace
                JOIN pg_catalog.pg_roles AS r ON r.oid = p.proowner
                WHERE n.nspname = 'public'
                  AND p.proname IN (
                    'auth_signup', 'auth_login_lookup',
                    'auth_bearer_lookup', 'join_group_by_invite',
                    'current_user_is_group_participant',
                    'current_user_is_group_host'
                  )
                """
            )
        ).mappings().all()
        assert len(functions) == 6
        for function in functions:
            assert function["owner_name"] == "twiggy_auth_owner"
            assert function["prosecdef"] is True
            assert function["app_can_execute"] is True
            assert function["public_can_execute"] is False
            assert function["proconfig"]
            assert any(
                setting.startswith("search_path=")
                for setting in function["proconfig"]
            )
            assert "row_security=off" in function["proconfig"]

        policies = connection.execute(
            text(
                """
                SELECT tablename, policyname, roles
                FROM pg_catalog.pg_policies
                WHERE schemaname = 'public'
                """
            )
        ).all()
        actual = {
            (row.tablename, row.policyname): row.roles
            for row in policies
        }
        required_existing = {
            ("users", "users_self"),
            ("user_profiles", "profiles_self"),
            ("api_tokens", "api_tokens_self"),
            ("carts", "carts_self"),
            ("cart_items", "cart_items_owner"),
            ("cart_snapshots", "cart_snapshots_owner"),
            ("order_previews", "order_previews_owner"),
            ("orders", "orders_self"),
            ("order_audits", "order_audits_self"),
            ("restaurants", "restaurants_public_read"),
            ("dishes", "dishes_public_read"),
        }
        assert required_existing <= actual.keys()
        required_additions = {
            ("group_orders", "group_orders_participant_select"),
            ("group_participants", "group_participants_visible"),
            ("group_contributions", "group_contributions_visible"),
            ("preference_memory", "preference_memory_self"),
        }
        assert required_additions <= actual.keys()
        for key in required_existing | required_additions:
            assert "twiggy_app" in actual[key]

        rls_enabled = connection.execute(
            text(
                """
                SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity,
                       pg_catalog.pg_get_userbyid(c.relowner) AS owner_name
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
                """
            )
        ).all()
        assert len(rls_enabled) == 15
        assert all(row.relrowsecurity for row in rls_enabled)
        assert all(
            row.owner_name != "twiggy_app" or row.relforcerowsecurity
            for row in rls_enabled
        )
    yield engine
    engine.dispose()


def _signup(connection, email: str) -> str:
    user_id = str(uuid4())
    connection.execute(
        text(
            "SELECT * FROM public.auth_signup("
            ":user_id, :email, :password_hash, false)"
        ),
        {
            "user_id": user_id,
            "email": email,
            "password_hash": "test-only-hash",
        },
    ).mappings().one()
    return user_id


def test_postgres_auth_bootstrap_and_token_lookup(rls_engine):
    with rls_engine.connect() as connection:
        transaction = connection.begin()
        try:
            email = f"rls-{uuid4()}@test.invalid"
            user_id = _signup(connection, email)
            login = connection.execute(
                text("SELECT * FROM public.auth_login_lookup(:email)"),
                {"email": email},
            ).mappings().one()
            assert login["user_id"] == user_id
            assert login["password_hash"] == "test-only-hash"

            connection.execute(
                text(
                    "SELECT set_config("
                    "'app.current_user_id', :user_id, true)"
                ),
                {"user_id": user_id},
            )
            token_id = str(uuid4())
            token_hash = str(uuid4())
            now = datetime.utcnow()
            connection.execute(
                text(
                    """
                    INSERT INTO public.api_tokens (
                        id, user_id, token_hash, requires_approval,
                        expires_at, revoked_at, created_at
                    )
                    VALUES (
                        :id, :user_id, :token_hash, false,
                        :expires_at, NULL, :created_at
                    )
                    """
                ),
                {
                    "id": token_id,
                    "user_id": user_id,
                    "token_hash": token_hash,
                    "expires_at": now + timedelta(hours=1),
                    "created_at": now,
                },
            )
            bearer = connection.execute(
                text("SELECT * FROM public.auth_bearer_lookup(:token_hash)"),
                {"token_hash": token_hash},
            ).mappings().one()
            assert bearer["user_id"] == user_id
            assert bearer["api_token_id"] == token_id
            assert connection.execute(
                text(
                    "SELECT * FROM public.auth_bearer_lookup(:token_hash)"
                ),
                {"token_hash": "nonexistent-token-hash"},
            ).first() is None
        finally:
            transaction.rollback()


def test_postgres_identity_missing_and_two_user_isolation(rls_engine):
    with rls_engine.connect() as connection:
        transaction = connection.begin()
        try:
            user_a = _signup(connection, f"rls-a-{uuid4()}@test.invalid")
            user_b = _signup(connection, f"rls-b-{uuid4()}@test.invalid")

            visible_without_identity = connection.execute(
                text(
                    "SELECT id FROM public.users "
                    "WHERE id IN (:user_a, :user_b)"
                ),
                {"user_a": user_a, "user_b": user_b},
            ).scalars().all()
            assert visible_without_identity == []

            for user_id in (user_a, user_b):
                connection.execute(
                    text(
                        "SELECT set_config("
                        "'app.current_user_id', :user_id, true)"
                    ),
                    {"user_id": user_id},
                )
                visible = connection.execute(
                    text(
                        "SELECT id FROM public.users "
                        "WHERE id IN (:user_a, :user_b)"
                    ),
                    {"user_a": user_a, "user_b": user_b},
                ).scalars().all()
                assert visible == [user_id]
        finally:
            transaction.rollback()


def test_postgres_transaction_reuse_and_pool_isolation(
    rls_engine, monkeypatch
):
    from backend.database import models

    monkeypatch.setattr(models, "RLS_AUTH_ENABLED", True)
    sessions = sessionmaker(bind=rls_engine, expire_on_commit=False)
    db = sessions()
    identity = f"transaction-{uuid4()}"
    try:
        models.set_rls_user(db, identity)
        read_identity = lambda: db.execute(
            text("SELECT current_setting('app.current_user_id', true)")
        ).scalar()
        assert read_identity() == identity
        db.commit()
        assert read_identity() == identity
        db.rollback()
        assert read_identity() == identity
    finally:
        models.clear_rls_user(db)
        db.close()

    with rls_engine.connect() as connection:
        assert connection.execute(
            text(
                "SELECT coalesce("
                "nullif(current_setting('app.current_user_id', true), ''), "
                "'<empty>')"
            )
        ).scalar() == "<empty>"


def test_postgres_concurrent_requests_keep_distinct_identity(
    rls_engine, monkeypatch
):
    from backend.database import models

    monkeypatch.setattr(models, "RLS_AUTH_ENABLED", True)
    sessions = sessionmaker(bind=rls_engine, expire_on_commit=False)
    barrier = Barrier(4)
    identities = [f"parallel-{uuid4()}" for _ in range(4)]

    def read_identity(identity: str) -> str:
        db = sessions()
        try:
            models.set_rls_user(db, identity)
            barrier.wait(timeout=10)
            return db.execute(
                text("SELECT current_setting('app.current_user_id', true)")
            ).scalar()
        finally:
            models.clear_rls_user(db)
            db.close()

    with ThreadPoolExecutor(max_workers=4) as executor:
        actual = list(executor.map(read_identity, identities))
    assert actual == identities


def test_postgres_group_invite_rls_and_public_catalog(rls_engine):
    with rls_engine.connect() as connection:
        transaction = connection.begin()
        try:
            host_id = _signup(connection, f"rls-host-{uuid4()}@test.invalid")
            guest_id = _signup(connection, f"rls-guest-{uuid4()}@test.invalid")
            outsider_id = _signup(
                connection, f"rls-outsider-{uuid4()}@test.invalid"
            )
            now = datetime.utcnow()
            cart_id = str(uuid4())
            group_id = str(uuid4())
            invite_token = str(uuid4())

            connection.execute(
                text(
                    "SELECT set_config("
                    "'app.current_user_id', :user_id, true)"
                ),
                {"user_id": host_id},
            )
            connection.execute(
                text(
                    """
                    INSERT INTO public.carts (
                        id, user_id, restaurant_id, version, created_at, updated_at
                    )
                    VALUES (:id, :user_id, NULL, 1, :created_at, :updated_at)
                    """
                ),
                {
                    "id": cart_id,
                    "user_id": host_id,
                    "created_at": now,
                    "updated_at": now,
                },
            )
            connection.execute(
                text(
                    """
                    INSERT INTO public.group_orders (
                        id, host_user_id, cart_id, invite_token,
                        expires_at, status, created_at
                    )
                    VALUES (
                        :id, :host_id, :cart_id, :invite_token,
                        :expires_at, 'OPEN', :created_at
                    )
                    """
                ),
                {
                    "id": group_id,
                    "host_id": host_id,
                    "cart_id": cart_id,
                    "invite_token": invite_token,
                    "expires_at": now + timedelta(hours=1),
                    "created_at": now,
                },
            )
            connection.execute(
                text(
                    """
                    INSERT INTO public.group_participants (
                        id, group_id, user_id, joined_at
                    )
                    VALUES (:id, :group_id, :user_id, :joined_at)
                    """
                ),
                {
                    "id": str(uuid4()),
                    "group_id": group_id,
                    "user_id": host_id,
                    "joined_at": now,
                },
            )

            connection.execute(
                text(
                    "SELECT set_config("
                    "'app.current_user_id', :user_id, true)"
                ),
                {"user_id": guest_id},
            )
            joined_group = connection.execute(
                text(
                    "SELECT public.join_group_by_invite("
                    ":invite_token, :participant_id)"
                ),
                {
                    "invite_token": invite_token,
                    "participant_id": str(uuid4()),
                },
            ).scalar()
            assert joined_group == group_id
            assert connection.execute(
                text("SELECT id FROM public.group_orders WHERE id = :group_id"),
                {"group_id": group_id},
            ).scalar() == group_id
            participants = connection.execute(
                text(
                    "SELECT user_id FROM public.group_participants "
                    "WHERE group_id = :group_id ORDER BY user_id"
                ),
                {"group_id": group_id},
            ).scalars().all()
            assert participants == sorted((host_id, guest_id))

            connection.execute(
                text("SELECT set_config('app.current_user_id', :user_id, true)"),
                {"user_id": outsider_id},
            )
            assert connection.execute(
                text("SELECT id FROM public.group_orders WHERE id = :group_id"),
                {"group_id": group_id},
            ).first() is None
            assert connection.execute(
                text(
                    "SELECT user_id FROM public.group_participants "
                    "WHERE group_id = :group_id"
                ),
                {"group_id": group_id},
            ).first() is None

            connection.execute(
                text(
                    "SELECT id FROM public.restaurants LIMIT 1"
                )
            ).all()
            connection.execute(text("SELECT id FROM public.dishes LIMIT 1")).all()
        finally:
            transaction.rollback()
