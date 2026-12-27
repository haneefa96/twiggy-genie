"""HTTP tests for real restaurant and menu discovery endpoints."""
from backend.database.models import Dish, Restaurant, SessionLocal


def test_restaurant_search_and_menu_return_catalog_data(client):
    with SessionLocal() as db:
        db.add(Restaurant(
            id="R-DISCOVERY-TEST",
            name="Discovery API Test Restaurant",
            city="Mumbai",
            cuisine="Indian",
            description="Test catalog row",
            lat=19.076,
            lng=72.878,
            rating=4.5,
            open_hours="10:00-23:00",
            is_open=True,
            price_band=2,
        ))
        db.flush()
        db.add(Dish(
            id="D-DISCOVERY-TEST",
            restaurant_id="R-DISCOVERY-TEST",
            name="Discovery API Test Dish",
            veg_type="veg",
            jain_friendly=True,
            spice_level=1,
            allergens=[],
            price=125,
            prep_minutes=15,
            rating=4.2,
        ))
        db.commit()

    restaurants = client.get("/api/restaurants", params={"city": "Mumbai"})
    assert restaurants.status_code == 200
    result = next(
        item for item in restaurants.json()["restaurants"]
        if item["id"] == "R-DISCOVERY-TEST"
    )
    assert result["name"] == "Discovery API Test Restaurant"

    menu = client.get("/api/restaurants/R-DISCOVERY-TEST/menu")
    assert menu.status_code == 200
    assert menu.json()["restaurant_id"] == "R-DISCOVERY-TEST"
    assert menu.json()["dishes"][0]["id"] == "D-DISCOVERY-TEST"
