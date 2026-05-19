from datetime import datetime, timezone
import logging
from fastapi import APIRouter, Depends, Request, BackgroundTasks
from fastapi.responses import RedirectResponse, JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import get_db
from app.services import shortener
from app.services.tracker import log_click
import redis.asyncio as aioredis
from app.config import settings

router = APIRouter(tags=["Redirect"])
redis_client = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
CACHE_TTL = 86400  # 24 hours


@router.get("/{slug}")
async def redirect(
    slug: str,
    request: Request,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    # Always fetch from DB so we can check is_active and expiry correctly
    url_obj = await shortener.get_url_by_slug(db, slug)

    if not url_obj:
        return JSONResponse(status_code=404, content={"detail": "Short URL not found"})

    # ── Paused check ────────────────────────────────────────────────────────
    if not url_obj.is_active:
        return JSONResponse(status_code=410, content={"detail": "This link is currently paused"})

    # ── Expiry check ────────────────────────────────────────────────────────
    if url_obj.expires_at:
        expires = url_obj.expires_at
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=timezone.utc)
        if datetime.now(timezone.utc) > expires:
            return JSONResponse(status_code=410, content={"detail": "This link has expired"})

    original_url = url_obj.original_url

    # ── Cache for future requests ────────────────────────────────────────────
    try:
        await redis_client.setex(f"slug:{slug}", CACHE_TTL, original_url)
    except Exception:
        pass

    # ── Log click asynchronously ─────────────────────────────────────────────
    try:
        xff = request.headers.get("x-forwarded-for")
        ip = xff.split(",")[0].strip() if xff else (request.client.host if request.client else None)
        background_tasks.add_task(
            log_click,
            url_obj.id,
            ip,
            request.headers.get("user-agent"),
            request.headers.get("referer"),
        )
    except Exception:
        pass

    if not (original_url.startswith("http://") or original_url.startswith("https://")):
        logging.warning("Refusing to redirect to unsafe URL: %s", original_url)
        return JSONResponse(status_code=400, content={"detail": "Invalid target URL scheme"})

    return RedirectResponse(url=original_url, status_code=302)