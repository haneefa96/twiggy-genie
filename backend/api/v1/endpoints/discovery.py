"""Public restaurant discovery endpoints backed by existing MCP tool handlers."""
import asyncio

from fastapi import APIRouter, HTTPException, Query, status

from backend.tool_handlers import search_restaurants, get_menu

router = APIRouter(prefix="/api", tags=["discovery"])


@router.get("/restaurants")
def search_restaurants_endpoint(
    city: str = Query(..., min_length=1, max_length=100),
    diet: str | None = Query(None),
    max_price_band: int | None = Query(None, ge=1, le=4),
    cuisine: str | None = Query(None, max_length=100),
    min_rating: float | None = Query(None, ge=0, le=5),
):
    """Search restaurants using the same handler used by MCP search."""
    try:
        return asyncio.run(search_restaurants.handle({
            "city": city,
            "diet": diet,
            "max_price_band": max_price_band,
            "cuisine": cuisine,
            "min_rating": min_rating,
        }))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get("/restaurants/{restaurant_id}/menu")
def get_menu_endpoint(restaurant_id: str):
    """Get a restaurant menu using the same handler used by MCP get_menu."""
    try:
        return asyncio.run(get_menu.handle({"restaurant_id": restaurant_id}))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
