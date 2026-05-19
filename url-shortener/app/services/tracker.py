from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import ClickEvent
from app.database import AsyncSessionLocal
import logging

try:
    from user_agents import parse as parse_ua
    UA_AVAILABLE = True
except ImportError:
    UA_AVAILABLE = False


async def log_click(
    short_url_id: int,
    ip_address: str | None,
    user_agent_str: str | None,
    referrer: str | None,
) -> None:
    device_type = None
    browser = None

    if UA_AVAILABLE and user_agent_str:
        ua = parse_ua(user_agent_str)
        device_type = "mobile" if ua.is_mobile else ("tablet" if ua.is_tablet else "desktop")
        browser = ua.browser.family

    # GeoIP lookup (graceful fallback if DB not available)
    country = await resolve_country(ip_address)

    event = ClickEvent(
        slug_id=short_url_id,
        timestamp=datetime.now(timezone.utc),
        ip_address=ip_address,
        country=country,
        device_type=device_type,
        browser=browser,
        referrer=referrer[:2048] if referrer else None,
    )

    logging.info(
        "Logging click: slug_id=%s ip=%s country=%s device=%s referrer=%s",
        short_url_id,
        ip_address,
        country,
        device_type,
        (referrer[:80] + "...") if referrer else None,
    )

    # Create a fresh DB session for background work
    async with AsyncSessionLocal() as db:
        db.add(event)
        await db.commit()


async def resolve_country(ip: str | None) -> str | None:
    if not ip or ip in ("127.0.0.1", "::1"):
        return None
    try:
        import geoip2.database
        db_path = "/app/GeoLite2-Country.mmdb"
        try:
            with geoip2.database.Reader(db_path) as reader:
                response = reader.country(ip)
                return response.country.name
        except FileNotFoundError:
            logging.warning(
                "GeoIP database not found at %s; country lookups will return None",
                db_path,
            )
            return None
    except Exception:
        return None
