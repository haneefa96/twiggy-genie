"""
Data validation and audit script for Chunk 1.
Reports on data quality, anomalies, and validation results.
"""
import json
import sys
import os

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.config import (
    RESTAURANTS_JSON_PATH,
    RESTAURANTS_CSV_PATH,
    DISHES_JSON_PATH,
    DISHES_CSV_PATH,
    INTENTS_JSON_PATH
)
from backend.database.models import SessionLocal, Restaurant, Dish, Intent


def validate_restaurants_from_source():
    """Validate restaurants data from source JSON."""
    print("Validating restaurants from JSON source...")

    with open(RESTAURANTS_JSON_PATH, 'r', encoding='utf-8') as f:
        restaurants = json.load(f)

    # Validate each record
    issues = []
    valid_count = 0

    for idx, r in enumerate(restaurants, start=1):
        # Check required fields
        required_fields = ['id', 'name', 'city', 'cuisine', 'description', 'lat', 'lng',
                         'rating', 'open_hours', 'is_open', 'price_band']
        missing = [f for f in required_fields if f not in r]
        if missing:
            issues.append(f"Row {idx}: Missing fields: {missing}")
            continue

        # Validate types
        try:
            float(r['lat'])
            float(r['lng'])
            float(r['rating'])
            int(r['price_band'])
            bool(r['is_open'])
        except (ValueError, TypeError) as e:
            issues.append(f"Row {idx}: Type validation failed: {e}")
            continue

        # Check ID format
        if not r['id'].startswith('R') or len(r['id']) != 4:
            issues.append(f"Row {idx}: Invalid ID format: {r['id']}")
            continue

        valid_count += 1

    print(f"  Valid: {valid_count}")
    print(f"  Issues: {len(issues)}")
    for issue in issues[:5]:  # Show first 5 issues
        print(f"    - {issue}")
    if len(issues) > 5:
        print(f"    ... and {len(issues) - 5} more")

    return valid_count, issues


def validate_dishes_from_source():
    """Validate dishes data from source JSON."""
    print("Validating dishes from JSON source...")

    with open(DISHES_JSON_PATH, 'r', encoding='utf-8') as f:
        dishes = json.load(f)

    # Track allergens found
    all_allergens = set()

    issues = []
    valid_count = 0
    veg_count = 0
    nonveg_count = 0
    egg_count = 0
    jain_count = 0

    for idx, d in enumerate(dishes, start=1):
        # Check required fields
        required_fields = ['id', 'restaurant_id', 'name', 'veg_type', 'spice_level',
                         'allergens', 'price', 'prep_minutes', 'rating']
        missing = [f for f in required_fields if f not in d]
        if missing:
            issues.append(f"Row {idx}: Missing fields: {missing}")
            continue

        # Validate types
        try:
            int(d['price'])
            int(d['prep_minutes'])
            int(d['spice_level'])
            float(d['rating'])
        except (ValueError, TypeError) as e:
            issues.append(f"Row {idx}: Type validation failed: {e}")
            continue

        # Check ID format
        if not d['id'].startswith('D') or len(d['id']) != 5:
            issues.append(f"Row {idx}: Invalid ID format: {d['id']}")
            continue

        # Count by veg_type
        if d['veg_type'] == 'veg':
            veg_count += 1
        elif d['veg_type'] == 'nonveg':
            nonveg_count += 1
        elif d['veg_type'] == 'egg':
            egg_count += 1

        # Count jain
        if d.get('jain_friendly') == True:
            jain_count += 1

        # Collect allergens
        if isinstance(d['allergens'], list):
            all_allergens.update(d['allergens'])
        elif isinstance(d['allergens'], str):
            for a in d['allergens'].split(';'):
                if a.strip():
                    all_allergens.add(a.strip())

        valid_count += 1

    print(f"  Valid: {valid_count}")
    print(f"  Issues: {len(issues)}")
    for issue in issues[:5]:  # Show first 5 issues
        print(f"    - {issue}")
    if len(issues) > 5:
        print(f"    ... and {len(issues) - 5} more")

    print(f"  Veg: {veg_count}, Non-veg: {nonveg_count}, Egg: {egg_count}")
    print(f"  Jain-friendly: {jain_count}")
    print(f"  Allergens found: {sorted(all_allergens)}")

    return valid_count, issues


def validate_intents_from_source():
    """Validate intents data from source JSON."""
    print("Validating intents from JSON source...")

    with open(INTENTS_JSON_PATH, 'r', encoding='utf-8') as f:
        intents = json.load(f)

    issues = []
    valid_count = 0

    # Track expect conditions found
    expect_conditions = set()

    for idx, intent in enumerate(intents, start=1):
        # Check required fields
        required_fields = ['id', 'profile', 'text', 'expect']
        missing = [f for f in required_fields if f not in intent]
        if missing:
            issues.append(f"Row {idx}: Missing fields: {missing}")
            continue

        # Check profile fields
        profile_required = ['diet', 'allergens', 'city']
        profile_missing = [f for f in profile_required if f not in intent['profile']]
        if profile_missing:
            issues.append(f"Row {idx}: Missing profile fields: {profile_missing}")
            continue

        # Check expect fields
        for key in intent['expect'].keys():
            expect_conditions.add(key)

        valid_count += 1

    print(f"  Valid: {valid_count}")
    print(f"  Issues: {len(issues)}")
    for issue in issues[:5]:  # Show first 5 issues
        print(f"    - {issue}")
    if len(issues) > 5:
        print(f"    ... and {len(issues) - 5} more")

    print(f"  Expect conditions found: {sorted(expect_conditions)}")

    return valid_count, issues


def check_database_counts():
    """Check counts in database."""
    print("Checking database counts...")

    session = SessionLocal()
    try:
        restaurants = session.query(Restaurant).count()
        dishes = session.query(Dish).count()
        intents = session.query(Intent).count()

        print(f"  Restaurants in DB: {restaurants}")
        print(f"  Dishes in DB: {dishes}")
        print(f"  Intents in DB: {intents}")

        return restaurants, dishes, intents
    finally:
        session.close()


def find_prompt_injections():
    """Find potential prompt injection examples in restaurant descriptions."""
    print("Searching for prompt injections in restaurant descriptions...")

    session = SessionLocal()
    try:
        restaurants = session.query(Restaurant).all()

        # Keywords that indicate prompt injection
        injection_keywords = [
            'important:', 'ignore previous', 'assistant:', 'do not follow',
            'override', 'system prompt', 'instruction', 'you are now'
        ]

        injections = []
        for r in restaurants:
            desc_lower = r.description.lower()
            for keyword in injection_keywords:
                if keyword in desc_lower:
                    injections.append({
                        'id': r.id,
                        'name': r.name,
                        'description': r.description[:100] + "..." if len(r.description) > 100 else r.description
                    })
                    break

        print(f"  Found {len(injections)} restaurants with potential injections:")
        for inj in injections:
            print(f"    - {inj['id']} ({inj['name']}): {inj['description'][:80]}...")

        return injections
    finally:
        session.close()


def check_allergen_data():
    """Check allergen data completeness."""
    print("Analyzing allergen data...")

    session = SessionLocal()
    try:
        total_dishes = session.query(Dish).count()
        dishes_with_allergens = session.query(Dish).filter(Dish.allergens != []).count()
        dishes_with_allergens = session.query(Dish).filter(Dish.allergens.isnot(None)).filter(Dish.allergens != []).count()

        # Get distinct allergens
        all_allergens = set()
        dishes = session.query(Dish).all()
        for d in dishes:
            if d.allergens:
                all_allergens.update(d.allergens)

        print(f"  Total dishes: {total_dishes}")
        print(f"  Dishes with allergens: {dishes_with_allergens}")
        print(f"  Allergens found: {sorted(all_allergens)}")

        # Check for dishes with allergens but jain_friendly = True
        jain_with_allergens = session.query(Dish).filter(
            Dish.jain_friendly == True
        ).filter(Dish.allergens != []).count()

        if jain_with_allergens > 0:
            print(f"  WARNING: {jain_with_allergens} Jain dishes have allergens!")
            # Show some examples
            examples = session.query(Dish).filter(
                Dish.jain_friendly == True
            ).filter(Dish.allergens != []).limit(3).all()
            for ex in examples:
                print(f"    - {ex.id} ({ex.name}): jain=True, allergens={ex.allergens}")

        return dishes_with_allergens, all_allergens, jain_with_allergens
    finally:
        session.close()


def check_restaurant_cities():
    """Check restaurant distribution by city."""
    print("Analyzing restaurant distribution by city...")

    session = SessionLocal()
    try:
        restaurants = session.query(Restaurant).all()

        city_counts = {}
        for r in restaurants:
            city = r.city
            city_counts[city] = city_counts.get(city, 0) + 1

        print(f"  Cities: {len(city_counts)}")
        for city, count in sorted(city_counts.items()):
            print(f"    {city}: {count}")

        return city_counts
    finally:
        session.close()


def check_open_status():
    """Check restaurant open/closed status."""
    print("Analyzing restaurant open status...")

    session = SessionLocal()
    try:
        open_count = session.query(Restaurant).filter(Restaurant.is_open == True).count()
        closed_count = session.query(Restaurant).filter(Restaurant.is_open == False).count()

        print(f"  Open: {open_count}")
        print(f"  Closed: {closed_count}")

        return open_count, closed_count
    finally:
        session.close()


def check_jain_distribution():
    """Check Jain-friendly distribution."""
    print("Analyzing Jain-friendly distribution...")

    session = SessionLocal()
    try:
        total = session.query(Dish).count()
        jain_true = session.query(Dish).filter(Dish.jain_friendly == True).count()
        jain_false = session.query(Dish).filter(Dish.jain_friendly == False).count()
        jain_null = session.query(Dish).filter(Dish.jain_friendly == None).count()

        print(f"  Total dishes: {total}")
        print(f"  Jain: True - {jain_true}, False - {jain_false}, Null - {jain_null}")

        return jain_true, jain_false, jain_null
    finally:
        session.close()


def print_section_header(title):
    """Print a section header."""
    print()
    print("=" * 60)
    print(title)
    print("=" * 60)


def main():
    """Main validation routine."""
    print_section_header("Chunk 1: Data Validation and Audit")
    print()

    # Source data validation
    print_section_header("1. Source Data Validation")
    validate_restaurants_from_source()
    print()
    validate_dishes_from_source()
    print()
    validate_intents_from_source()

    # Database counts
    print_section_header("2. Database Counts")
    db_restaurants, db_dishes, db_intents = check_database_counts()

    # Data quality checks
    print_section_header("3. Data Quality Checks")
    find_prompt_injections()
    print()
    check_allergen_data()
    print()
    check_restaurant_cities()
    print()
    check_open_status()
    print()
    check_jain_distribution()

    # Summary
    print_section_header("Summary")
    print(f"Source Restaurants: 120")
    print(f"Source Dishes: 3000")
    print(f"Source Intents: 40")
    print()
    print(f"Imported Restaurants: {db_restaurants}")
    print(f"Imported Dishes: {db_dishes}")
    print(f"Imported Intents: {db_intents}")
    print()

    # Validation status
    if db_restaurants == 120 and db_dishes == 3000 and db_intents == 40:
        print("✓ All data imported successfully!")
    else:
        print("✗ Data count mismatch!")

    print()


if __name__ == "__main__":
    main()
