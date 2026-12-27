import asyncio

from backend.services.weather_recommendation_service import WeatherRecommendationService


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


class FakeAsyncClient:
    def __init__(self, *args, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def get(self, url, params=None):
        if "geocoding" in url:
            return FakeResponse({"results": [{
                "name": "Mumbai",
                "latitude": 19.076,
                "longitude": 72.8777,
            }]})
        return FakeResponse({"current": {
            "temperature_2m": 32,
            "precipitation": 0,
            "weather_code": 0,
        }})


def test_real_weather_provider_mapping(monkeypatch):
    import httpx
    monkeypatch.setattr(httpx, "AsyncClient", FakeAsyncClient)
    result = asyncio.run(WeatherRecommendationService.recommendations("Mumbai"))
    assert result["available"] is True
    assert result["provider"] == "open-meteo"
    assert result["temperature_c"] == 32
    assert "cold dessert" in result["suggested_categories"]
