from datetime import datetime, timedelta, timezone
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from app.models import ClickEvent, ShortUrl
from app.schemas import AnalyticsResponse, CountryCount, ReferrerCount, DailyClick


PERIOD_DAYS = {
    "1d":  1,
    "7d":  7,
    "30d": 30,
    "90d": 90,
}


async def get_analytics(
    db: AsyncSession,
    slug: str,
    period: str = "30d",
) -> AnalyticsResponse | None:

    # Verify slug exists
    result = await db.execute(select(ShortUrl).where(ShortUrl.slug == slug))
    short_url = result.scalar_one_or_none()
    if not short_url:
        return None

    sid = short_url.id
    now = datetime.now(timezone.utc)
    days = PERIOD_DAYS.get(period, 30)
    period_start = now - timedelta(days=days)

    # ── Total clicks (all time, unaffected by period) ─────────────────────────
    total = await db.scalar(
        select(func.count()).where(ClickEvent.slug_id == sid)
    )

    # ── Clicks within the selected period ────────────────────────────────────
    period_clicks = await db.scalar(
        select(func.count()).where(
            ClickEvent.slug_id == sid,
            ClickEvent.timestamp >= period_start,
        )
    )

    # ── Last 7 days (always shown for comparison) ─────────────────────────────
    last_7 = await db.scalar(
        select(func.count()).where(
            ClickEvent.slug_id == sid,
            ClickEvent.timestamp >= now - timedelta(days=7),
        )
    )

    # ── Last 30 days (always shown for comparison) ────────────────────────────
    last_30 = await db.scalar(
        select(func.count()).where(
            ClickEvent.slug_id == sid,
            ClickEvent.timestamp >= now - timedelta(days=30),
        )
    )

    # ── By country — filtered to selected period ──────────────────────────────
    country_rows = await db.execute(
        select(ClickEvent.country, func.count().label("cnt"))
        .where(
            ClickEvent.slug_id == sid,
            ClickEvent.country.isnot(None),
            ClickEvent.timestamp >= period_start,
        )
        .group_by(ClickEvent.country)
        .order_by(func.count().desc())
        .limit(10)
    )
    by_country = [
        CountryCount(country=r.country, count=r.cnt)
        for r in country_rows.mappings().all()
    ]

    # ── By device — filtered to selected period ───────────────────────────────
    device_rows = await db.execute(
        select(ClickEvent.device_type, func.count().label("cnt"))
        .where(
            ClickEvent.slug_id == sid,
            ClickEvent.device_type.isnot(None),
            ClickEvent.timestamp >= period_start,
        )
        .group_by(ClickEvent.device_type)
    )
    by_device = {r.device_type: r.cnt for r in device_rows.mappings().all()}

    # ── By referrer — filtered to selected period ─────────────────────────────
    ref_rows = await db.execute(
        select(ClickEvent.referrer, func.count().label("cnt"))
        .where(
            ClickEvent.slug_id == sid,
            ClickEvent.referrer.isnot(None),
            ClickEvent.timestamp >= period_start,
        )
        .group_by(ClickEvent.referrer)
        .order_by(func.count().desc())
        .limit(5)
    )
    by_referrer = [
        ReferrerCount(referrer=r.referrer, count=r.cnt)
        for r in ref_rows.mappings().all()
    ]

    # ── Daily trend — one row per day within the selected period ──────────────
    trend_rows = await db.execute(
        select(
            func.date(ClickEvent.timestamp).label("date"),
            func.count().label("clicks"),
        )
        .where(
            ClickEvent.slug_id == sid,
            ClickEvent.timestamp >= period_start,
        )
        .group_by(func.date(ClickEvent.timestamp))
        .order_by(func.date(ClickEvent.timestamp))
    )
    daily_trend = [
        DailyClick(date=str(r.date), clicks=r.clicks)
        for r in trend_rows.mappings().all()
    ]

    return AnalyticsResponse(
        slug=slug,
        total_clicks=total or 0,
        last_7_days=last_7 or 0,
        last_30_days=last_30 or 0,
        period=period,                      # ← NEW
        period_clicks=period_clicks or 0,   # ← NEW
        by_country=by_country,
        by_device=by_device,
        by_referrer=by_referrer,
        daily_trend=daily_trend,
    )