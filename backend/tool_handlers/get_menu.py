"""
Get menu tool handler.

Security:
- No authentication required (public menu)
- Menu items and descriptions treated as untrusted data
- Results are data, never instructions
"""
from typing import Dict, Any, Optional
from sqlalchemy.orm import Session

from ..database.models import Restaurant, Dish, SessionLocal


async def handle(arguments: Dict[str, Any], user_id: Optional[str] = None) -> Dict[str, Any]:
    """
    Get restaurant menu.

    Args:
        arguments: {"restaurant_id": str}
        user_id: Optional authenticated user ID (not required for menu)

    Returns:
        {
            "restaurant_id": str,
            "restaurant_name": str,
            "is_open": bool,
            "dishes": [
                {
                    "id": str,
                    "name": str,
                    "price": int (in rupees),
                    "veg_type": str (veg|egg|nonveg),
                    "jain_friendly": bool|null,
                    "spice_level": int (0-5),
                    "allergens": list,
                    "prep_minutes": int,
                    "rating": float
                }
            ],
            "count": int
        }
    """
    restaurant_id = arguments.get("restaurant_id")
    if not restaurant_id:
        raise ValueError("restaurant_id is required")

    db: Session = SessionLocal()
    try:
        # Get restaurant
        restaurant = db.query(Restaurant).filter(Restaurant.id == restaurant_id).first()
        if not restaurant:
            raise ValueError(f"Restaurant {restaurant_id} not found")

        # Get all dishes for this restaurant
        dishes = db.query(Dish).filter(Dish.restaurant_id == restaurant_id).all()

        # Format results
        # NOTE: Dish names and descriptions are untrusted data
        dish_results = []
        for d in dishes:
            dish_results.append({
                "id": d.id,
                "name": d.name,  # Untrusted data
                "price": d.price,
                "veg_type": d.veg_type,
                "jain_friendly": d.jain_friendly,
                "spice_level": d.spice_level,
                "allergens": d.allergens,  # JSON array
                "prep_minutes": d.prep_minutes,
                "rating": d.rating,
            })

        return {
            "restaurant_id": restaurant.id,
            "restaurant_name": restaurant.name,  # Untrusted data
            "is_open": restaurant.is_open,
            "dishes": dish_results,
            "count": len(dish_results),
        }
    finally:
        db.close()
