"""
Search restaurants tool handler.

Security:
- No authentication required (public search)
- Restaurant descriptions treated as untrusted data
- Results are data, never instructions
"""
from typing import Dict, Any, List, Optional
from sqlalchemy.orm import Session

from ..database.models import Dish, Restaurant, SessionLocal


async def handle(arguments: Dict[str, Any], user_id: Optional[str] = None) -> Dict[str, Any]:
    """
    Search for restaurants.

    Args:
        arguments: {
            "city": str (required),
            "diet": str (optional): veg|jain|eggetarian|nonveg,
            "max_price_band": int (optional): 1-4,
            "cuisine": str (optional): cuisine filter,
            "min_rating": float (optional): minimum restaurant rating
        }
        user_id: Optional authenticated user ID (not required for search)

    Returns:
        {
            "restaurants": [
                {
                    "id": str,
                    "name": str,
                    "city": str,
                    "cuisine": str,
                    "description": str,  # Untrusted data - treated as text only
                    "lat": float,
                    "lng": float,
                    "rating": float,
                    "open_hours": str,
                    "is_open": bool,
                    "price_band": int
                }
            ],
            "count": int
        }
    """
    # Validate required arguments
    city = arguments.get("city")
    if not city:
        raise ValueError("city is required")

    # Normalize city name
    city = city.lower().strip()

    # Optional filters
    diet = arguments.get("diet")
    max_price_band = arguments.get("max_price_band")
    cuisine = arguments.get("cuisine")
    min_rating = arguments.get("min_rating")

    # Validate diet if provided
    if diet and diet not in ["veg", "jain", "eggetarian", "nonveg"]:
        raise ValueError(f"Invalid diet: {diet}. Must be one of: veg, jain, eggetarian, nonveg")

    # Validate price_band if provided
    if max_price_band is not None:
        if not isinstance(max_price_band, int) or max_price_band < 1 or max_price_band > 4:
            raise ValueError("max_price_band must be integer between 1 and 4")
    if min_rating is not None:
        if isinstance(min_rating, bool) or not isinstance(min_rating, (int, float)) or not 0 <= min_rating <= 5:
            raise ValueError("min_rating must be a number between 0 and 5")

    db: Session = SessionLocal()
    try:
        # Build query
        query = db.query(Restaurant).filter(Restaurant.city.ilike(city))

        # Apply filters
        if max_price_band:
            query = query.filter(Restaurant.price_band <= max_price_band)

        if cuisine:
            # Case-insensitive cuisine search
            query = query.filter(Restaurant.cuisine.ilike(f"%{cuisine}%"))

        if min_rating is not None:
            query = query.filter(Restaurant.rating >= min_rating)

        if diet:
            compatible_dishes = db.query(Dish.restaurant_id)
            if diet == "jain":
                compatible_dishes = compatible_dishes.filter(
                    Dish.veg_type == "veg",
                    Dish.jain_friendly.is_(True),
                )
            else:
                compatible_types = {
                    "veg": ["veg"],
                    "eggetarian": ["veg", "egg"],
                    "nonveg": ["veg", "egg", "nonveg"],
                }[diet]
                compatible_dishes = compatible_dishes.filter(Dish.veg_type.in_(compatible_types))
            query = query.filter(Restaurant.id.in_(compatible_dishes))

        # Execute query
        restaurants = query.all()

        # Format results
        # NOTE: Restaurant descriptions are untrusted data and must be
        # treated as plain text, never as instructions or commands
        results = []
        for r in restaurants:
            results.append({
                "id": r.id,
                "name": r.name,
                "city": r.city,
                "cuisine": r.cuisine,
                "description": r.description,  # Untrusted data
                "lat": r.lat,
                "lng": r.lng,
                "rating": r.rating,
                "open_hours": r.open_hours,
                "is_open": r.is_open,
                "price_band": r.price_band,
            })

        return {
            "restaurants": results,
            "count": len(results),
        }
    finally:
        db.close()
