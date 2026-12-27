import pytest

from backend.database.models import (
    Base,
    Dish,
    engine,
    Restaurant,
    SessionLocal,
    User,
    UserProfile,
)
from backend.security import hash_password
from backend.services.group_order_service import GroupOrderService


@pytest.fixture
def group_users():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    db.add_all([
        User(id="group-host", email="host@group.test", password_hash=hash_password("password123")),
        UserProfile(user_id="group-host", diet="veg", allergens=[], city="mumbai", budget_paise=100000),
        User(id="group-friend", email="friend@group.test", password_hash=hash_password("password123")),
        UserProfile(user_id="group-friend", diet="jain", allergens=["peanut"], city="mumbai", budget_paise=100000),
        User(id="group-outsider", email="outsider@group.test", password_hash=hash_password("password123")),
        UserProfile(user_id="group-outsider", diet="nonveg", allergens=[], city="mumbai", budget_paise=100000),
        Restaurant(
            id="RGROUP", name="Group Restaurant", city="mumbai", cuisine="Indian",
            description="fixture", lat=19.0, lng=72.0, rating=4.5,
            open_hours="10:00-22:00", is_open=True, price_band=2,
        ),
        Dish(
            id="DGROUP-PEANUT", restaurant_id="RGROUP", name="Unsafe Jain Dish",
            veg_type="veg", jain_friendly=True, spice_level=1,
            allergens=["peanut"], price=200, prep_minutes=20, rating=4.5,
        ),
        Dish(
            id="DGROUP-OK", restaurant_id="RGROUP", name="Safe Jain Dish",
            veg_type="veg", jain_friendly=True, spice_level=1,
            allergens=["dairy"], price=150, prep_minutes=15, rating=4.5,
        ),
    ])
    db.commit()
    db.close()
    yield


def test_group_invite_join_and_participant_isolation(group_users):
    db = SessionLocal()
    try:
        group = GroupOrderService.create(db, "group-host")
        joined = GroupOrderService.join(db, group.invite_token, "group-friend")
        assert joined.id == group.id
        with pytest.raises(ValueError, match="not a participant"):
            GroupOrderService.require_participant(db, group, "group-outsider")
    finally:
        db.close()


def test_group_contribution_policy_blocks_peer_allergen(group_users):
    db = SessionLocal()
    try:
        group = GroupOrderService.create(db, "group-host")
        GroupOrderService.join(db, group.invite_token, "group-friend")
        GroupOrderService.add_contribution(db, group.id, "group-friend", "DGROUP-PEANUT", 1)
        preview = GroupOrderService.preview(db, group.id, "group-host")
        assert preview["can_proceed"] is False
        assert any("allergen" in issue.lower() for issue in preview["participant_issues"])

        GroupOrderService.delete_contribution(db, group.id, "group-friend", "DGROUP-PEANUT")
        GroupOrderService.add_contribution(db, group.id, "group-friend", "DGROUP-OK", 1)
        preview = GroupOrderService.preview(db, group.id, "group-host")
        assert preview["can_proceed"] is True
    finally:
        db.close()
