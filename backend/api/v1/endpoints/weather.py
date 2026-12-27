"""Optional real-weather recommendations."""
from fastapi import APIRouter, Depends, HTTPException, Query, status

from backend.dependencies import get_current_user_from_header
from backend.services.weather_recommendation_service import WeatherRecommendationService


router = APIRouter(prefix="/api/weather", tags=["weather"])


@router.get("/recommendations")
async def weather_recommendations(
    city: str = Query(min_length=1, max_length=100),
    current_user=Depends(get_current_user_from_header),
):
    try:
        return await WeatherRecommendationService.recommendations(city)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Real weather data is temporarily unavailable.",
        )
