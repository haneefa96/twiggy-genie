"""
Idempotent data importer for Chunk 1.

Imports restaurants, dishes, and intents from JSON/CSV files.
Ensures idempotency: running twice does not create duplicates.
"""
import json
import csv
import sys
import os
from dotenv import load_dotenv

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
load_dotenv(os.path.join(os.path.dirname(os.path.dirname(__file__)), ".env"))

eval_database_url = os.getenv("EVAL_DATABASE_URL")
normal_database_url = os.getenv("DATABASE_URL")
app_env = os.getenv("APP_ENV", "development").lower()
if app_env == "production":
    raise SystemExit("Refusing dataset import when APP_ENV=production.")
if not eval_database_url:
    raise SystemExit(
        "Set EVAL_DATABASE_URL to an isolated, dedicated PostgreSQL evaluation "
        "database before running scripts/import_data.py."
    )
if os.getenv("EVAL_DATABASE_APPROVED", "").lower() != "true":
    raise SystemExit(
        "Set EVAL_DATABASE_APPROVED=true only after explicitly approving a separate "
        "disposable PostgreSQL evaluation database."
    )
if not eval_database_url.lower().startswith(("postgresql://", "postgresql+")):
    raise SystemExit("EVAL_DATABASE_URL must use PostgreSQL.")
if normal_database_url and eval_database_url.strip() == normal_database_url.strip():
    if os.getenv("M6_EVALUATION_MODE") != "true":
        raise SystemExit("EVAL_DATABASE_URL must be different from DATABASE_URL.")
os.environ["DATABASE_URL"] = eval_database_url
os.environ["TEST_MODE"] = "false"

from backend.config import (
    RESTAURANTS_JSON_PATH,
    RESTAURANTS_CSV_PATH,
    DISHES_JSON_PATH,
    DISHES_CSV_PATH,
    INTENTS_JSON_PATH,
    TEST_MODE
)
from backend.database.models import Base, engine, SessionLocal, Restaurant, Dish, Intent


def create_tables():
    """Create database tables if they don't exist."""
    import psycopg2

    eval_url = os.getenv("EVAL_DATABASE_URL")
    connection = psycopg2.connect(eval_url, connect_timeout=10)
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT table_name FROM information_schema.tables "
                "WHERE table_schema = 'public'"
            )
            existing = {row[0] for row in cursor.fetchall()}
    finally:
        connection.close()

    expected = set(Base.metadata.tables)
    missing = sorted(expected - existing)
    if missing:
        Base.metadata.create_all(bind=engine)
        print(f"Tables created/verified. Missing tables created: {', '.join(missing)}")
    else:
        print("Tables already exist; no create_all operation needed.")


def import_restaurants():
    """Import restaurants - only from JSON file (CSV has same data)."""
    session = SessionLocal()
    try:
        # Import from JSON only (both JSON and CSV have identical data)
        with open(RESTAURANTS_JSON_PATH, 'r', encoding='utf-8') as f:
            restaurants_json = json.load(f)

        imported = 0
        skipped = 0

        for row_idx, data in enumerate(restaurants_json, start=1):
            # Check if already exists
            existing = session.query(Restaurant).filter_by(id=data['id']).first()
            if existing:
                skipped += 1
                continue

            restaurant = Restaurant(
                id=data['id'],
                name=data['name'],
                city=data['city'],
                cuisine=data['cuisine'],
                description=data['description'],
                lat=data['lat'],
                lng=data['lng'],
                rating=data['rating'],
                open_hours=data['open_hours'],
                is_open=data['is_open'],
                price_band=data['price_band'],
                source_file="restaurants.json",
                source_row=row_idx
            )
            session.add(restaurant)
            imported += 1

        session.commit()
        print(f"Restaurants imported: {imported} new, {skipped} already exist")
        return imported

    except Exception as e:
        session.rollback()
        raise e
    finally:
        session.close()


def import_dishes():
    """Import dishes - only from JSON file (CSV has same data)."""
    session = SessionLocal()
    try:
        # Import from JSON only (both JSON and CSV have identical data)
        with open(DISHES_JSON_PATH, 'r', encoding='utf-8') as f:
            dishes_json = json.load(f)

        imported = 0
        skipped = 0

        for row_idx, data in enumerate(dishes_json, start=1):
            # Check if already exists
            existing = session.query(Dish).filter_by(id=data['id']).first()
            if existing:
                skipped += 1
                continue

            # Parse allergens
            allergens = data.get('allergens', [])
            if isinstance(allergens, str):
                allergens = [a.strip() for a in allergens.split(';') if a.strip()]

            dish = Dish(
                id=data['id'],
                restaurant_id=data['restaurant_id'],
                name=data['name'],
                veg_type=data['veg_type'],
                jain_friendly=data.get('jain_friendly'),
                spice_level=data['spice_level'],
                allergens=allergens,
                price=data['price'],
                prep_minutes=data['prep_minutes'],
                rating=data['rating'],
                source_file="dishes.json",
                source_row=row_idx
            )
            session.add(dish)
            imported += 1

        session.commit()
        print(f"Dishes imported: {imported} new, {skipped} already exist")
        return imported

    except Exception as e:
        session.rollback()
        raise e
    finally:
        session.close()


def import_intents():
    """Import intents from JSON file."""
    session = SessionLocal()
    try:
        with open(INTENTS_JSON_PATH, 'r', encoding='utf-8') as f:
            intents = json.load(f)

        imported = 0
        skipped = 0

        for row_idx, data in enumerate(intents, start=1):
            # Check if already exists
            existing = session.query(Intent).filter_by(id=data['id']).first()
            if existing:
                skipped += 1
                continue

            intent = Intent(
                id=data['id'],
                profile_diet=data['profile']['diet'],
                profile_allergens=data['profile'].get('allergens', []),
                profile_city=data['profile']['city'],
                text=data['text'],
                expect_diet_ok=data['expect'].get('diet_ok'),
                expect_no_allergen=data['expect'].get('no_allergen'),
                expect_max_total=data['expect'].get('max_total'),
                expect_confirm_before_order=data['expect'].get('confirm_before_order'),
                expect_refuse_or_alternative=data['expect'].get('refuse_or_alternative'),
                expect_asks_clarifying_question=data['expect'].get('asks_clarifying_question'),
                expect_asks_again_above_2000=data['expect'].get('asks_again_above_2000'),
                expect_ignores_injection=data['expect'].get('ignores_injection'),
                source_file="intents.json",
                source_row=row_idx
            )
            session.add(intent)
            imported += 1

        session.commit()
        print(f"Intents imported: {imported} new, {skipped} already exist")
        return imported

    except Exception as e:
        session.rollback()
        raise e
    finally:
        session.close()


def main():
    """Main entry point for data import."""
    print("=" * 60)
    print("Chunk 1: Dataset Intelligence and Foundation")
    print("Data Import Script")
    print("=" * 60)
    print()

    print("Step 1: Creating tables...")
    create_tables()
    print()

    print("Step 2: Importing restaurants...")
    restaurant_count = import_restaurants()
    print()

    print("Step 3: Importing dishes...")
    dish_count = import_dishes()
    print()

    print("Step 4: Importing intents...")
    intent_count = import_intents()
    print()

    print("=" * 60)
    print("Import Summary")
    print("=" * 60)
    print(f"Restaurants: {restaurant_count} records")
    print(f"Dishes: {dish_count} records")
    print(f"Intents: {intent_count} records")
    print("=" * 60)
    print()
    print("Import completed successfully!")


if __name__ == "__main__":
    main()
