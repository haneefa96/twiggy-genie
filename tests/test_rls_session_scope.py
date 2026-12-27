import os

import pytest
from sqlalchemy import text

from backend.database import models
from backend.database.models import (
    clear_rls_user,
    open_app_session,
    scoped_app_session,
    set_rls_user,
)


def test_scoped_app_session_requires_authenticated_user():
    with pytest.raises(RuntimeError, match="Authenticated user identity"):
        with scoped_app_session(""):
            pass


def test_rls_mode_rejects_unscoped_application_sessions(monkeypatch):
    monkeypatch.setattr(models, "RLS_AUTH_ENABLED", True)
    with pytest.raises(RuntimeError, match="Authenticated user identity"):
        models.open_app_session()


def test_scoped_app_session_closes_and_clears_identity():
    with scoped_app_session("test-user") as db:
        assert db.info.get("rls_user_id") == "test-user"
    assert db.info.get("rls_user_id") is None


def test_session_identity_can_be_cleared_between_requests():
    db = open_app_session("test-user-a")
    try:
        assert db.info.get("rls_user_id") == "test-user-a"
        clear_rls_user(db)
        assert db.info.get("rls_user_id") is None
        set_rls_user(db, "test-user-b")
        assert db.info.get("rls_user_id") == "test-user-b"
    finally:
        clear_rls_user(db)
        db.close()


@pytest.mark.skipif(
    not os.getenv("RLS_TEST_DATABASE_URL"),
    reason="Requires an explicitly configured disposable PostgreSQL RLS test database",
)
def test_postgresql_pool_reuses_no_identity():
    from sqlalchemy import create_engine

    engine = create_engine(
        os.environ["RLS_TEST_DATABASE_URL"],
        pool_size=2,
        max_overflow=0,
    )
    with engine.connect() as connection:
        connection.execute(
            text("SELECT set_config('app.current_user_id', 'user-a', true)")
        )
        connection.rollback()

    with engine.connect() as connection:
        value = connection.execute(
            text(
                "SELECT coalesce("
                "nullif(current_setting('app.current_user_id', true), ''), "
                "'<empty>'"
                ")"
            )
        ).scalar()
        assert value == "<empty>"
