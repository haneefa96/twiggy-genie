"""Deterministic local delivery-time estimates; no live routing or GPS is used."""
import math
from typing import Optional, Sequence

from sqlalchemy.orm import Session

from ..database.models import Dish, Restaurant

AVERAGE_TRAVEL_SPEED_KMH = 20


def estimate_delivery_eta_minutes(
    db: Session,
    restaurant_id: str,
    dish_ids: Sequence[str],
    delivery_lat: Optional[float],
    delivery_lng: Optional[float],
) -> Optional[int]:
    """Estimate max dish preparation time plus straight-line travel time."""
    if delivery_lat is None or delivery_lng is None or not dish_ids:
        return None

    restaurant = db.query(Restaurant).filter(Restaurant.id == restaurant_id).first()
    dishes = db.query(Dish).filter(Dish.id.in_(dish_ids)).all()
    if not restaurant or not dishes or len(dishes) != len(set(dish_ids)):
        return None

    latitude_delta = math.radians(delivery_lat - restaurant.lat)
    longitude_delta = math.radians(delivery_lng - restaurant.lng)
    restaurant_lat = math.radians(restaurant.lat)
    delivery_latitude = math.radians(delivery_lat)
    haversine = (
        math.sin(latitude_delta / 2) ** 2
        + math.cos(restaurant_lat)
        * math.cos(delivery_latitude)
        * math.sin(longitude_delta / 2) ** 2
    )
    distance_km = 6371 * 2 * math.asin(min(1, math.sqrt(haversine)))
    travel_minutes = math.ceil(distance_km * 60 / AVERAGE_TRAVEL_SPEED_KMH)
    preparation_minutes = max(dish.prep_minutes for dish in dishes)
    return preparation_minutes + travel_minutes
