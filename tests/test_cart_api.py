"""HTTP integration tests for authenticated cart operations."""
from backend.database.models import Dish, Restaurant, SessionLocal


def _seed_cart_catalog():
    with SessionLocal() as db:
        db.add(Restaurant(
            id="R-CART-TEST",
            name="Cart API Test Restaurant",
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
        db.add(Restaurant(
            id="R-CART-OTHER",
            name="Other Cart API Test Restaurant",
            city="Mumbai",
            cuisine="Indian",
            description="Second test catalog row",
            lat=19.077,
            lng=72.879,
            rating=4.4,
            open_hours="10:00-23:00",
            is_open=True,
            price_band=2,
        ))
        db.flush()
        db.add_all([
            Dish(
                id="D-CART-1",
                restaurant_id="R-CART-TEST",
                name="Cart Test Dish One",
                veg_type="veg",
                jain_friendly=True,
                spice_level=1,
                allergens=[],
                price=130,
                prep_minutes=15,
                rating=4.2,
            ),
            Dish(
                id="D-CART-2",
                restaurant_id="R-CART-TEST",
                name="Cart Test Dish Two",
                veg_type="veg",
                jain_friendly=True,
                spice_level=2,
                allergens=[],
                price=70,
                prep_minutes=12,
                rating=4.0,
            ),
            Dish(
                id="D-CART-3",
                restaurant_id="R-CART-OTHER",
                name="Cart Test Dish Three",
                veg_type="veg",
                jain_friendly=True,
                spice_level=1,
                allergens=[],
                price=90,
                prep_minutes=10,
                rating=4.1,
            ),
        ])
        db.commit()


def _login(client, email):
    signup = client.post("/api/auth/signup", json={
        "email": email,
        "password": "cart-test-password",
    })
    assert signup.status_code == 200
    login = client.post("/api/auth/login", json={
        "email": email,
        "password": "cart-test-password",
    })
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['token']}"}


def test_cart_add_update_remove_persists_backend_totals(client):
    _seed_cart_catalog()
    headers = _login(client, "cart-owner@example.com")
    cart_response = client.post("/api/carts", headers=headers)
    assert cart_response.status_code == 200
    cart_id = cart_response.json()["id"]

    first_add = client.post(
        f"/api/carts/{cart_id}/items",
        headers=headers,
        json={"dish_id": "D-CART-1", "quantity": 2},
    )
    second_add = client.post(
        f"/api/carts/{cart_id}/items",
        headers=headers,
        json={"dish_id": "D-CART-2", "quantity": 1},
    )
    assert first_add.status_code == 200
    assert second_add.status_code == 200

    details = client.get(f"/api/carts/{cart_id}/details", headers=headers).json()
    assert details["subtotal_paise"] == 33000
    assert details["total_paise"] == 33000
    item_one = next(item for item in details["items"] if item["dish_id"] == "D-CART-1")
    item_two = next(item for item in details["items"] if item["dish_id"] == "D-CART-2")

    update = client.put(
        f"/api/carts/{cart_id}/items/{item_one['item_id']}",
        headers=headers,
        json={"quantity": 3},
    )
    assert update.status_code == 200
    updated = client.get(f"/api/carts/{cart_id}/details", headers=headers).json()
    assert updated["subtotal_paise"] == 46000

    remove_first = client.delete(
        f"/api/carts/{cart_id}/items/{item_one['item_id']}",
        headers=headers,
    )
    assert remove_first.status_code == 200
    remaining = client.get(f"/api/carts/{cart_id}/details", headers=headers).json()
    assert [item["dish_id"] for item in remaining["items"]] == ["D-CART-2"]
    assert remaining["subtotal_paise"] == 7000

    remove_last = client.delete(
        f"/api/carts/{cart_id}/items/{item_two['item_id']}",
        headers=headers,
    )
    assert remove_last.status_code == 200
    empty = client.get(f"/api/carts/{cart_id}/details", headers=headers).json()
    assert empty["items"] == []
    assert empty["subtotal_paise"] == 0
    assert empty["total_paise"] == 0
    assert empty["restaurant_id"] is None

    switch_restaurant = client.post(
        f"/api/carts/{cart_id}/items",
        headers=headers,
        json={"dish_id": "D-CART-3", "quantity": 1},
    )
    assert switch_restaurant.status_code == 200
    switched = client.get(f"/api/carts/{cart_id}/details", headers=headers).json()
    assert switched["restaurant_id"] == "R-CART-OTHER"
    assert [item["dish_id"] for item in switched["items"]] == ["D-CART-3"]


def test_cart_routes_enforce_authentication_and_cart_ownership(client):
    _seed_cart_catalog()
    owner_headers = _login(client, "cart-owner-isolation@example.com")
    other_headers = _login(client, "cart-other-isolation@example.com")
    cart_id = client.post("/api/carts", headers=owner_headers).json()["id"]
    added = client.post(
        f"/api/carts/{cart_id}/items",
        headers=owner_headers,
        json={"dish_id": "D-CART-1", "quantity": 1},
    )
    assert added.status_code == 200
    item_id = client.get(
        f"/api/carts/{cart_id}/details",
        headers=owner_headers,
    ).json()["items"][0]["item_id"]

    assert client.get(f"/api/carts/{cart_id}/details").status_code == 401
    assert client.delete(
        f"/api/carts/{cart_id}/items/{item_id}"
    ).status_code == 401
    assert client.get(
        f"/api/carts/{cart_id}/details",
        headers=other_headers,
    ).status_code == 403
    assert client.post(
        f"/api/carts/{cart_id}/items",
        headers=other_headers,
        json={"dish_id": "D-CART-2", "quantity": 1},
    ).status_code == 403
    assert client.delete(
        f"/api/carts/{cart_id}/items/{item_id}",
        headers=other_headers,
    ).status_code == 403

    owner_details = client.get(
        f"/api/carts/{cart_id}/details",
        headers=owner_headers,
    ).json()
    assert [item["dish_id"] for item in owner_details["items"]] == ["D-CART-1"]
