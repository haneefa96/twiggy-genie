"""MCP server exposing the existing Twiggy Genie commerce handlers."""
import logging
import os
from datetime import datetime, timezone
from typing import Annotated, Literal, Optional

from mcp.server import MCPServer
from mcp.server.mcpserver.context import Context
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import Field
from sqlalchemy import text
from starlette.requests import Request
from starlette.responses import JSONResponse

from .database.models import (
    APIToken,
    BootstrapSessionLocal,
    SessionLocal,
)
from .config import ALLOWED_HOSTS, APP_ENV, CORS_ORIGINS, RLS_AUTH_ENABLED
from .mcp_schemas import (
    AddToCartResult,
    CancelOrderResult,
    CartResult,
    MenuResult,
    OrderPreviewResult,
    PlaceOrderResult,
    RestaurantSearchResult,
    TrackOrderResult,
)
from .security import hash_token
from .tool_handlers import (
    add_to_cart,
    cancel_order,
    get_menu,
    place_order,
    preview_order,
    search_restaurants,
    track_order,
    view_cart,
)

logger = logging.getLogger(__name__)
mcp = MCPServer("twiggy-genie", version="0.1.0", log_level="INFO")

DietFilter = Literal["veg", "jain", "eggetarian", "nonveg"]


def _token_from_context(ctx: Optional[Context]) -> Optional[str]:
    if ctx is None:
        return os.getenv("TWIGGY_API_TOKEN")

    request = ctx.request_context.request
    if request is not None:
        authorization = getattr(request, "headers", {}).get("authorization", "")
        scheme, separator, token = authorization.partition(" ")
        if not separator or scheme.lower() != "bearer" or not token.strip():
            return None
        return token.strip()

    return os.getenv("TWIGGY_API_TOKEN")


def get_authenticated_user(ctx: Optional[Context] = None) -> Optional[str]:
    """Resolve the request's bearer token to its owner; stdio may use its local env token."""
    token = _token_from_context(ctx)
    if not token:
        return None

    if RLS_AUTH_ENABLED:
        db = BootstrapSessionLocal()
        try:
            row = db.execute(
                text(
                    "SELECT * FROM public.auth_bearer_lookup("
                    ":token_hash"
                    ")"
                ),
                {"token_hash": hash_token(token)},
            ).mappings().first()
        finally:
            db.close()
        if not row or row["revoked_at"] is not None:
            return None
        expiry = row["expires_at"]
        if expiry is not None:
            now = datetime.now(timezone.utc)
            if getattr(expiry, "tzinfo", None) is None:
                now = now.replace(tzinfo=None)
            if now >= expiry:
                return None
        return row["user_id"]

    db = SessionLocal()
    try:
        token_record = db.query(APIToken).filter(
            APIToken.token_hash == hash_token(token),
            APIToken.revoked_at.is_(None),
        ).first()
        if not token_record:
            return None

        if token_record.expires_at:
            expiry = token_record.expires_at
            now = datetime.now(timezone.utc)
            if expiry.tzinfo is None:
                now = now.replace(tzinfo=None)
            if now >= expiry:
                return None

        return token_record.user_id
    finally:
        db.close()


def _require_user(ctx: Optional[Context]) -> str:
    user_id = get_authenticated_user(ctx)
    if not user_id:
        raise ValueError("Authentication required")
    return user_id


def _http_transport_security() -> Optional[TransportSecuritySettings]:
    if APP_ENV != "production":
        return None

    allowed_hosts = [
        allowed_host
        for configured_host in ALLOWED_HOSTS
        for allowed_host in (configured_host, f"{configured_host}:*")
    ]
    return TransportSecuritySettings(
        allowed_hosts=allowed_hosts,
        allowed_origins=CORS_ORIGINS,
    )


@mcp.custom_route("/health", methods=["GET"], include_in_schema=False)
async def health_check(_request: Request) -> JSONResponse:
    return JSONResponse({"status": "ok"})


@mcp.tool(structured_output=True)
async def search_restaurants_tool(
    city: Annotated[str, Field(min_length=1, max_length=100)],
    diet: Optional[DietFilter] = None,
    max_price_band: Optional[Annotated[int, Field(ge=1, le=4)]] = None,
    cuisine: Optional[Annotated[str, Field(max_length=100)]] = None,
    min_rating: Optional[Annotated[float, Field(ge=0, le=5)]] = None,
) -> RestaurantSearchResult:
    """Search restaurants by city, dietary compatibility, cuisine, price, or rating."""
    result = await search_restaurants.handle({
        "city": city,
        "diet": diet,
        "max_price_band": max_price_band,
        "cuisine": cuisine,
        "min_rating": min_rating,
    })
    return RestaurantSearchResult.model_validate(result)


@mcp.tool(structured_output=True)
async def get_menu_tool(
    restaurant_id: Annotated[str, Field(min_length=1, max_length=100)],
) -> MenuResult:
    """Get menu details including price, dietary tags, allergens, and preparation time."""
    return MenuResult.model_validate(await get_menu.handle({"restaurant_id": restaurant_id}))


@mcp.tool(structured_output=True)
async def add_to_cart_tool(
    dish_id: Annotated[str, Field(min_length=1, max_length=100)],
    quantity: Annotated[int, Field(ge=1, le=100)] = 1,
    ctx: Optional[Context] = None,
) -> AddToCartResult:
    """Add a dish to the authenticated user's cart."""
    result = await add_to_cart.handle(
        {"dish_id": dish_id, "quantity": quantity},
        user_id=_require_user(ctx),
    )
    return AddToCartResult.model_validate(result)


@mcp.tool(structured_output=True)
async def view_cart_tool(ctx: Optional[Context] = None) -> CartResult:
    """View the authenticated user's cart and totals."""
    result = await view_cart.handle({}, user_id=_require_user(ctx))
    return CartResult.model_validate(result)


@mcp.tool(structured_output=True)
async def preview_order_tool(ctx: Optional[Context] = None) -> OrderPreviewResult:
    """Preview and validate the user's cart; this does not approve or place an order."""
    result = await preview_order.handle({}, user_id=_require_user(ctx))
    return OrderPreviewResult.model_validate(result)


@mcp.tool(structured_output=True)
async def place_order_tool(
    preview_id: Annotated[str, Field(min_length=1, max_length=100)],
    idempotency_key: Optional[Annotated[str, Field(min_length=1, max_length=100)]] = None,
    ctx: Optional[Context] = None,
) -> PlaceOrderResult:
    """Create a pending order using a valid, user-bound preview confirmation ID."""
    result = await place_order.handle(
        {"preview_id": preview_id, "idempotency_key": idempotency_key},
        user_id=_require_user(ctx),
    )
    return PlaceOrderResult.model_validate(result)


@mcp.tool(structured_output=True)
async def track_order_tool(
    order_id: Annotated[str, Field(min_length=1, max_length=100)],
    ctx: Optional[Context] = None,
) -> TrackOrderResult:
    """Retrieve status and validation details for the authenticated user's order."""
    result = await track_order.handle({"order_id": order_id}, user_id=_require_user(ctx))
    return TrackOrderResult.model_validate(result)


@mcp.tool(structured_output=True)
async def cancel_order_tool(
    order_id: Annotated[str, Field(min_length=1, max_length=100)],
    ctx: Optional[Context] = None,
) -> CancelOrderResult:
    """Cancel the authenticated user's order if it has not been placed."""
    result = await cancel_order.handle({"order_id": order_id}, user_id=_require_user(ctx))
    return CancelOrderResult.model_validate(result)


if __name__ == "__main__":
    import sys

    if "--http" in sys.argv or "--port" in sys.argv:
        port = int(os.getenv("PORT", "8001"))
        if "--port" in sys.argv:
            index = sys.argv.index("--port")
            if index + 1 < len(sys.argv):
                port = int(sys.argv[index + 1])
        logger.info("Starting MCP server on HTTP port %s", port)
        host = "0.0.0.0" if APP_ENV == "production" else "127.0.0.1"
        mcp.run(
            transport="streamable-http",
            port=port,
            host=host,
            streamable_http_path="/mcp",
            transport_security=_http_transport_security(),
        )
    else:
        logger.info("Starting MCP server on stdio")
        mcp.run()
