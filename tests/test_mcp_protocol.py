"""MCP SDK registration, schema, authentication, and client interoperability tests."""
import asyncio
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client
from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker
from starlette.testclient import TestClient

from backend import mcp_server_v2 as mcp_server
from backend.database.models import (
    APIToken,
    Base,
    Dish,
    engine,
    Restaurant,
    SessionLocal,
    User,
    UserProfile,
)
from backend.mcp_server_v2 import (
    add_to_cart_tool,
    get_authenticated_user,
    get_menu_tool,
    mcp,
    search_restaurants_tool,
)
from backend.security import generate_token, hash_password, hash_token


EXPECTED_TOOLS = {
    "search_restaurants_tool",
    "get_menu_tool",
    "add_to_cart_tool",
    "view_cart_tool",
    "preview_order_tool",
    "place_order_tool",
    "track_order_tool",
    "cancel_order_tool",
}


def _seed_protocol_data(session_factory=SessionLocal):
    db = session_factory()
    token = generate_token()
    try:
        db.add_all([
            User(
                id="mcp_protocol_user",
                email="mcp-protocol@example.test",
                password_hash=hash_password("test-password"),
            ),
            UserProfile(
                user_id="mcp_protocol_user",
                diet="veg",
                allergens=[],
                city="mumbai",
                budget_paise=100000,
            ),
            Restaurant(
                id="RPROTO",
                name="Protocol Fixture",
                city="mumbai",
                cuisine="Indian",
                description="Test data only",
                lat=19.0,
                lng=72.0,
                rating=4.5,
                open_hours="10:00-22:00",
                is_open=True,
                price_band=2,
            ),
            Dish(
                id="DPROTO",
                restaurant_id="RPROTO",
                name="Protocol Dish",
                veg_type="veg",
                jain_friendly=True,
                spice_level=1,
                allergens=[],
                price=100,
                prep_minutes=15,
                rating=4.5,
            ),
            APIToken(
                id="mcp_protocol_token",
                user_id="mcp_protocol_user",
                token_hash=hash_token(token),
                requires_approval=True,
                expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
            ),
        ])
        db.commit()
        return token
    finally:
        db.close()


def test_mcp_server_initialization_and_eight_tools():
    assert mcp.name == "twiggy-genie"
    assert mcp.version == "0.1.0"
    assert set(mcp._tool_manager._tools) == EXPECTED_TOOLS


def test_mcp_health_route_is_available():
    with TestClient(mcp.streamable_http_app()) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_production_mcp_transport_security_uses_configured_allowlists(monkeypatch):
    monkeypatch.setattr(mcp_server, "APP_ENV", "production")
    monkeypatch.setattr(mcp_server, "ALLOWED_HOSTS", ["twiggy-mcp.onrender.com"])
    monkeypatch.setattr(mcp_server, "CORS_ORIGINS", ["https://twiggy-demo.vercel.app"])

    settings = mcp_server._http_transport_security()

    assert settings is not None
    assert settings.enable_dns_rebinding_protection
    assert settings.allowed_hosts == [
        "twiggy-mcp.onrender.com",
        "twiggy-mcp.onrender.com:*",
    ]
    assert settings.allowed_origins == ["https://twiggy-demo.vercel.app"]


def test_all_tools_have_typed_input_and_output_schemas():
    for registered_tool in mcp._tool_manager._tools.values():
        assert registered_tool.fn_metadata.arg_model is not None
        input_schema = registered_tool.fn_metadata.arg_model.model_json_schema()
        assert input_schema["type"] == "object"
        assert "properties" in input_schema
        assert registered_tool.output_schema is not None
        assert registered_tool.output_schema["type"] == "object"
        assert "properties" in registered_tool.output_schema


def test_public_tools_return_structured_results():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        db.add(Restaurant(
            id="R-MCP-UNIT",
            name="Unit Fixture",
            city="mumbai",
            cuisine="Indian",
            description="Fixture",
            lat=19,
            lng=72,
            rating=4.2,
            open_hours="10:00-22:00",
            is_open=True,
            price_band=2,
        ))
        db.commit()
    finally:
        db.close()

    search = asyncio.run(search_restaurants_tool(city="mumbai"))
    assert any(item.id == "R-MCP-UNIT" for item in search.restaurants)

    menu = asyncio.run(get_menu_tool(restaurant_id="R-MCP-UNIT"))
    assert menu.restaurant_id == "R-MCP-UNIT"
    assert menu.dishes == []


def test_protected_tool_rejects_missing_authentication(monkeypatch):
    monkeypatch.delenv("TWIGGY_API_TOKEN", raising=False)
    try:
        asyncio.run(add_to_cart_tool(dish_id="DPROTO"))
    except ValueError as exc:
        assert "Authentication required" in str(exc)
    else:
        raise AssertionError("Protected MCP tool accepted an unauthenticated call")


def test_http_request_auth_does_not_fall_back_to_stdio_environment_token(monkeypatch):
    Base.metadata.create_all(bind=engine)
    token = _seed_protocol_data()
    monkeypatch.setenv("TWIGGY_API_TOKEN", token)
    http_context = SimpleNamespace(
        request_context=SimpleNamespace(
            request=SimpleNamespace(headers={}),
        )
    )
    assert get_authenticated_user(http_context) is None


def test_http_request_auth_is_per_user_and_checks_revocation_and_expiry(monkeypatch):
    Base.metadata.create_all(bind=engine)
    token = _seed_protocol_data()
    request_context = lambda value: SimpleNamespace(
        request_context=SimpleNamespace(
            request=SimpleNamespace(headers={"authorization": f"Bearer {value}"}),
        )
    )
    assert get_authenticated_user(request_context(token)) == "mcp_protocol_user"

    db = SessionLocal()
    try:
        record = db.query(APIToken).filter(APIToken.id == "mcp_protocol_token").one()
        record.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        db.commit()
    finally:
        db.close()
    assert get_authenticated_user(request_context(token)) is None

    db = SessionLocal()
    try:
        record = db.query(APIToken).filter(APIToken.id == "mcp_protocol_token").one()
        record.expires_at = datetime.now(timezone.utc) + timedelta(hours=1)
        record.revoked_at = datetime.now(timezone.utc)
        db.commit()
    finally:
        db.close()
    assert get_authenticated_user(request_context(token)) is None


def test_actual_mcp_client_discovers_and_invokes_tools():
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as database_file:
        database_path = database_file.name
    shared_engine = create_engine(URL.create("sqlite", database=database_path))
    try:
        Base.metadata.create_all(bind=shared_engine)
        shared_sessions = sessionmaker(bind=shared_engine)
        token = _seed_protocol_data(shared_sessions)
        parameters = StdioServerParameters(
            command=sys.executable,
            args=["-m", "backend.mcp_server_v2"],
            cwd=os.getcwd(),
            env={
                **os.environ,
                "DATABASE_URL": URL.create("sqlite", database=database_path).render_as_string(
                    hide_password=False
                ),
                "TEST_MODE": "false",
                "TWIGGY_API_TOKEN": token,
            },
        )

        async def run_client():
            async with stdio_client(parameters) as (read_stream, write_stream):
                async with ClientSession(read_stream, write_stream) as session:
                    await session.initialize()
                    tools = await session.list_tools()
                    assert {tool.name for tool in tools.tools} == EXPECTED_TOOLS
                    assert all(tool.output_schema for tool in tools.tools)

                    search = await session.call_tool(
                        "search_restaurants_tool",
                        {"city": "mumbai"},
                        read_timeout_seconds=15,
                    )
                    assert not search.is_error
                    assert "RPROTO" in str(search.structured_content)

                    menu = await session.call_tool(
                        "get_menu_tool",
                        {"restaurant_id": "RPROTO"},
                        read_timeout_seconds=15,
                    )
                    assert not menu.is_error
                    assert menu.structured_content["dishes"][0]["id"] == "DPROTO"

                    add_result = await session.call_tool(
                        "add_to_cart_tool",
                        {"dish_id": "DPROTO", "quantity": 2},
                        read_timeout_seconds=15,
                    )
                    assert not add_result.is_error
                    assert add_result.structured_content["quantity"] == 2

                    cart = await session.call_tool("view_cart_tool", {}, read_timeout_seconds=15)
                    assert cart.structured_content["total_paise"] == 20000

                    preview = await session.call_tool("preview_order_tool", {}, read_timeout_seconds=15)
                    assert not preview.is_error
                    preview_id = preview.structured_content["preview_id"]

                    pending = await session.call_tool(
                        "place_order_tool",
                        {"preview_id": preview_id},
                        read_timeout_seconds=15,
                    )
                    assert not pending.is_error
                    order_id = pending.structured_content["order_id"]

                    tracked = await session.call_tool(
                        "track_order_tool",
                        {"order_id": order_id},
                        read_timeout_seconds=15,
                    )
                    assert tracked.structured_content["status"] == "PENDING"

                    cancelled = await session.call_tool(
                        "cancel_order_tool",
                        {"order_id": order_id},
                        read_timeout_seconds=15,
                    )
                    assert cancelled.structured_content["status"] == "CANCELLED"

        asyncio.run(run_client())
    finally:
        shared_engine.dispose()
        os.unlink(database_path)
