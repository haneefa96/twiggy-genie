-- Database schema for Twiggy Genie Chunk 1
-- This file documents the database structure (not used for migrations in Chunk 1)

-- Restaurants table
CREATE TABLE restaurants (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    city TEXT NOT NULL,
    cuisine TEXT NOT NULL,
    description TEXT NOT NULL,
    lat FLOAT NOT NULL,
    lng FLOAT NOT NULL,
    rating FLOAT NOT NULL,
    open_hours TEXT NOT NULL,
    is_open BOOLEAN NOT NULL,
    price_band INTEGER NOT NULL,
    source_file TEXT,
    source_row INTEGER
);

-- Dishes table
CREATE TABLE dishes (
    id TEXT PRIMARY KEY,
    restaurant_id TEXT NOT NULL INDEX,
    name TEXT NOT NULL,
    veg_type TEXT NOT NULL,
    jain_friendly BOOLEAN,
    spice_level INTEGER NOT NULL,
    allergens TEXT[],
    price INTEGER NOT NULL,
    prep_minutes INTEGER NOT NULL,
    rating FLOAT NOT NULL,
    source_file TEXT,
    source_row INTEGER
);

-- Intents table
CREATE TABLE intents (
    id INTEGER PRIMARY KEY,
    profile_diet TEXT NOT NULL,
    profile_allergens TEXT[],
    profile_city TEXT NOT NULL,
    text TEXT NOT NULL,
    expect_diet_ok BOOLEAN,
    expect_no_allergen TEXT,
    expect_max_total INTEGER,
    expect_confirm_before_order BOOLEAN,
    expect_refuse_or_alternative BOOLEAN,
    expect_asks_clarifying_question BOOLEAN,
    expect_asks_again_above_2000 BOOLEAN,
    expect_ignores_injection BOOLEAN,
    source_file TEXT,
    source_row INTEGER
);
