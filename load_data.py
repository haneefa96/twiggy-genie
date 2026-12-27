"""Load restaurant and dish data into PostgreSQL database."""
import json
from backend.database.models import SessionLocal, Restaurant, Dish, Intent

def load_restaurants():
    """Load restaurants from JSON file."""
    db = SessionLocal()
    try:
        # Check if data already loaded
        count = db.query(Restaurant).count()
        if count > 0:
            print(f"⚠️  Restaurants already loaded ({count} records). Skipping.")
            return count

        # Load from JSON
        with open('restaurants.json', 'r', encoding='utf-8') as f:
            data = json.load(f)

        restaurants = []
        for idx, item in enumerate(data):
            restaurant = Restaurant(
                id=item['id'],
                name=item['name'],
                city=item['city'],
                cuisine=item['cuisine'],
                description=item['description'],
                lat=item['lat'],
                lng=item['lng'],
                rating=item['rating'],
                open_hours=item['open_hours'],
                is_open=item['is_open'],
                price_band=item['price_band'],
                source_file='restaurants.json',
                source_row=idx
            )
            restaurants.append(restaurant)

        db.bulk_save_objects(restaurants)
        db.commit()
        print(f"✅ Loaded {len(restaurants)} restaurants")
        return len(restaurants)
    except Exception as e:
        db.rollback()
        print(f"❌ Error loading restaurants: {e}")
        raise
    finally:
        db.close()


def load_dishes():
    """Load dishes from JSON file."""
    db = SessionLocal()
    try:
        # Check if data already loaded
        count = db.query(Dish).count()
        if count > 0:
            print(f"⚠️  Dishes already loaded ({count} records). Skipping.")
            return count

        # Load from JSON
        with open('dishes.json', 'r', encoding='utf-8') as f:
            data = json.load(f)

        dishes = []
        for idx, item in enumerate(data):
            dish = Dish(
                id=item['id'],
                restaurant_id=item['restaurant_id'],
                name=item['name'],
                veg_type=item['veg_type'],
                jain_friendly=item.get('jain_friendly'),
                spice_level=item['spice_level'],
                allergens=item.get('allergens', []),
                price=item['price'],
                prep_minutes=item['prep_minutes'],
                rating=item['rating'],
                source_file='dishes.json',
                source_row=idx
            )
            dishes.append(dish)

        db.bulk_save_objects(dishes)
        db.commit()
        print(f"✅ Loaded {len(dishes)} dishes")
        return len(dishes)
    except Exception as e:
        db.rollback()
        print(f"❌ Error loading dishes: {e}")
        raise
    finally:
        db.close()


def load_intents():
    """Load intents from JSON file."""
    db = SessionLocal()
    try:
        # Check if data already loaded
        count = db.query(Intent).count()
        if count > 0:
            print(f"⚠️  Intents already loaded ({count} records). Skipping.")
            return count

        # Load from JSON
        with open('intents.json', 'r', encoding='utf-8') as f:
            data = json.load(f)

        intents = []
        for idx, item in enumerate(data):
            # Extract nested profile and expect fields
            profile = item.get('profile', {})
            expect = item.get('expect', {})

            # Handle allergens which can be string or list
            allergens = profile.get('allergens', [])
            if isinstance(allergens, str):
                allergens = [allergens] if allergens else []

            intent = Intent(
                profile_diet=profile.get('diet'),
                profile_allergens=allergens,
                profile_city=profile.get('city'),
                text=item['text'],
                expect_diet_ok=expect.get('diet_ok'),
                expect_no_allergen=expect.get('no_allergen'),
                expect_max_total=expect.get('max_total'),
                expect_confirm_before_order=expect.get('confirm_before_order'),
                expect_refuse_or_alternative=expect.get('refuse_or_alternative'),
                expect_asks_clarifying_question=expect.get('asks_clarifying_question'),
                expect_asks_again_above_2000=expect.get('asks_again_above_2000'),
                expect_ignores_injection=expect.get('ignores_injection'),
                source_file='intents.json',
                source_row=idx
            )
            intents.append(intent)

        db.bulk_save_objects(intents)
        db.commit()
        print(f"✅ Loaded {len(intents)} intents")
        return len(intents)
    except Exception as e:
        db.rollback()
        print(f"❌ Error loading intents: {e}")
        raise
    finally:
        db.close()


if __name__ == "__main__":
    print("=" * 60)
    print("LOADING DATA INTO POSTGRESQL")
    print("=" * 60)

    r_count = load_restaurants()
    d_count = load_dishes()
    i_count = load_intents()

    print()
    print("=" * 60)
    print("DATA LOAD COMPLETE")
    print("=" * 60)
    print(f"Restaurants: {r_count}")
    print(f"Dishes: {d_count}")
    print(f"Intents: {i_count}")
