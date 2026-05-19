import math
from datetime import datetime, timezone
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query, status
import redis.asyncio as aioredis
from app.config import settings
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import get_db
from app.auth import get_current_user
from app.models import User
from app.schemas import UrlCreate, UrlUpdate, UrlResponse, PaginatedUrlResponse
from app.services import shortener

router = APIRouter(prefix="/urls", tags=["URLs"])
CACHE_TTL = 86400


def _to_response(url, click_count: int = 0, last_clicked_at=None) -> UrlResponse:
    return UrlResponse(
        slug=url.slug,
        original_url=url.original_url,
        short_url=shortener.build_short_url(url.slug),
        created_at=url.created_at,
        expires_at=url.expires_at,
        total_clicks=click_count,
        is_active=url.is_active,
        last_clicked_at=last_clicked_at,    # ← NEW
    )


@router.post("", response_model=UrlResponse, status_code=status.HTTP_201_CREATED)
async def create_url(
    payload: UrlCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        url = await shortener.create_short_url(
            db=db,
            original_url=str(payload.original_url),
            owner=current_user,
            custom_slug=payload.custom_slug,
            expires_at=payload.expires_at,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return _to_response(url, click_count=0, last_clicked_at=None)


@router.get("", response_model=PaginatedUrlResponse)
async def list_urls(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    page: int = Query(default=1, ge=1, description="Page number"),
    limit: int = Query(default=20, ge=1, le=100, description="Items per page"),
    search: str | None = Query(default=None, description="Search by slug or original URL"),           # ← NEW
    status: str | None = Query(default=None, description="Filter by status: active | paused | expired"),  # ← NEW
):
    # Validate status value if provided
    if status and status not in ("active", "paused", "expired"):
        raise HTTPException(
            status_code=400,
            detail="status must be one of: active, paused, expired"
        )

    results, total = await shortener.get_urls_for_user(
        db, current_user, page, limit,
        search=search,
        status=status,
    )

    items = [
        _to_response(url, click_count, last_clicked_at)
        for url, click_count, last_clicked_at in results   # ← now unpacks 3 values
    ]

    return PaginatedUrlResponse(
        items=items,
        total=total,
        page=page,
        limit=limit,
        pages=math.ceil(total / limit) if total else 0,
    )


@router.patch("/{slug}", response_model=UrlResponse)
async def update_url(
    slug: str,
    payload: UrlUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    updated = await shortener.update_short_url(
        db=db,
        slug=slug,
        owner=current_user,
        new_original_url=str(payload.original_url) if payload.original_url else None,
        new_expires_at=payload.expires_at,
    )
    if not updated:
        raise HTTPException(status_code=404, detail="URL not found or not yours")
    # Update Redis cache proactively so redirects use the new URL immediately
    try:
        redis_client = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
        await redis_client.setex(f"slug:{slug}", CACHE_TTL, updated.original_url)
    except Exception:
        pass
    click_count = await shortener.get_click_count(db, updated.id)
    return _to_response(updated, click_count)


@router.post("/{slug}/toggle", response_model=UrlResponse)  # ← NEW
async def toggle_url(
    slug: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Pause an active link or resume a paused one."""
    url = await shortener.toggle_url_active(db, slug, current_user)
    if not url:
        raise HTTPException(status_code=404, detail="URL not found or not yours")
    click_count = await shortener.get_click_count(db, url.id)
    return _to_response(url, click_count)


@router.delete("/{slug}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_url(
    slug: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    deleted = await shortener.soft_delete_url(db, slug, current_user)
    if not deleted:
        raise HTTPException(status_code=404, detail="URL not found or not yours")
    # Invalidate cache on delete
    try:
        redis_client = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
        await redis_client.delete(f"slug:{slug}")
    except Exception:
        pass

@router.get("/{slug}", response_model=UrlResponse)
async def get_url(slug: str, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)):
    url = await shortener.get_url_by_slug(db, slug)
    if not url or url.owner_id != current_user.id:
        raise HTTPException(status_code=404, detail="URL not found")
    click_count = await shortener.get_click_count(db, url.id)
    return _to_response(url, click_count)