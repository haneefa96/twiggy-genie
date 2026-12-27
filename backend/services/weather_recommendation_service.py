"""Real optional weather context using Open-Meteo, with graceful unavailable state."""
from datetime import datetime

import httpx


class WeatherRecommendationService:
    @staticmethod
    def _meal_period(hour: int) -> str:
        if 5 <= hour < 11:
            return "breakfast"
        if 11 <= hour < 16:
            return "lunch"
        if 16 <= hour < 20:
            return "evening_snacks"
        return "dinner"

    @staticmethod
    async def recommendations(city: str) -> dict:
        if not city.strip():
            raise ValueError("City is required")

        async with httpx.AsyncClient(timeout=8.0) as client:
            geocode = await client.get(
                "https://geocoding-api.open-meteo.com/v1/search",
                params={"name": city, "count": 1, "language": "en", "format": "json"},
            )
            geocode.raise_for_status()
            locations = geocode.json().get("results") or []
            if not locations:
                return {"available": False, "reason": "City weather location not found", "provider": "open-meteo"}

            location = locations[0]
            forecast = await client.get(
                "https://api.open-meteo.com/v1/forecast",
                params={
                    "latitude": location["latitude"],
                    "longitude": location["longitude"],
                    "current": "temperature_2m,precipitation,weather_code",
                    "timezone": "auto",
                },
            )
            forecast.raise_for_status()
            current = forecast.json().get("current") or {}

        period = WeatherRecommendationService._meal_period(datetime.now().hour)
        temperature = current.get("temperature_2m")
        precipitation = current.get("precipitation", 0)
        weather_code = current.get("weather_code")

        if precipitation and precipitation > 0:
            dishes = ["hot soup", "masala chai", "pakora", "warm rice bowl"]
        elif temperature is not None and temperature >= 30:
            dishes = ["cool lassi", "fresh salad", "light rice meal", "cold dessert"]
        elif temperature is not None and temperature <= 18:
            dishes = ["hot soup", "biryani", "dosa", "warm curry"]
        else:
            dishes = ["biryani", "dosa", "light curry", "snack bowl"]

        return {
            "available": True,
            "provider": "open-meteo",
            "city": location["name"],
            "period": period,
            "temperature_c": temperature,
            "precipitation_mm": precipitation,
            "weather_code": weather_code,
            "suggested_categories": dishes,
            "note": "Optional suggestion based on current weather; it never places an order.",
        }
