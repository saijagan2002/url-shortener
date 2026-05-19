from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import get_db
from app.auth import get_current_user
from app.models import User
from app.schemas import AnalyticsResponse
from app.services.analytics import get_analytics, PERIOD_DAYS

router = APIRouter(prefix="/urls", tags=["Analytics"])


@router.get("/{slug}/analytics", response_model=AnalyticsResponse)
async def analytics(
    slug: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    period: str = Query(
        default="30d",
        description="Time window for analytics. Options: 1d, 7d, 30d, 90d",
    ),
):
    if period not in PERIOD_DAYS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid period '{period}'. Must be one of: {', '.join(PERIOD_DAYS.keys())}",
        )

    data = await get_analytics(db, slug, period=period)
    if not data:
        raise HTTPException(status_code=404, detail="URL not found")
    return data