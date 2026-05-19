import string
import random
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from app.models import ShortUrl, ClickEvent, User
from app.config import settings

ALPHABET = string.ascii_letters + string.digits


def generate_slug(length: int = 6) -> str:
    return "".join(random.choices(ALPHABET, k=length))


async def create_short_url(
    db: AsyncSession,
    original_url: str,
    owner: User,
    custom_slug: str | None = None,
    expires_at: datetime | None = None,
) -> ShortUrl:
    slug = custom_slug or generate_slug()

    existing = await db.execute(select(ShortUrl).where(ShortUrl.slug == slug))
    if existing.scalar_one_or_none():
        if custom_slug:
            raise ValueError("Custom slug already taken")
        slug = generate_slug(8)

    url = ShortUrl(
        slug=slug,
        original_url=original_url,
        owner_id=owner.id,
        expires_at=expires_at,
    )
    db.add(url)
    await db.commit()
    await db.refresh(url)
    return url


async def update_short_url(
    db: AsyncSession,
    slug: str,
    owner: User,
    new_original_url: str | None = None,
    new_expires_at: datetime | None = None,
) -> ShortUrl | None:
    url = await get_url_by_slug(db, slug)
    if not url or url.owner_id != owner.id:
        return None
    if new_original_url is not None:
        url.original_url = new_original_url
    if new_expires_at is not None:
        url.expires_at = new_expires_at
    await db.commit()
    await db.refresh(url)
    return url


async def toggle_url_active(
    db: AsyncSession,
    slug: str,
    owner: User,
) -> ShortUrl | None:
    """Flip is_active: active → paused, paused → active."""
    url = await get_url_by_slug(db, slug)
    if not url or url.owner_id != owner.id:
        return None
    url.is_active = not url.is_active
    await db.commit()
    await db.refresh(url)
    return url


async def get_urls_for_user(
    db: AsyncSession,
    owner: User,
    page: int = 1,
    limit: int = 20,
    search: str | None = None,
    status: str | None = None,
) -> tuple[list[tuple], int]:
    """
    Returns (list of (ShortUrl, click_count, last_clicked_at), total_count).

    Filters:
      search → matches slug or original_url (case-insensitive)
      status → "active" | "paused" | "expired"
    """
    now = datetime.now(timezone.utc)
    offset = (page - 1) * limit

    # ── Base filter conditions ────────────────────────────────────────────────
    conditions = [
        ShortUrl.owner_id == owner.id,
        ShortUrl.is_deleted == False,
    ]

    # ── Search filter ─────────────────────────────────────────────────────────
    if search:
        term = f"%{search.lower()}%"
        conditions.append(
            func.lower(ShortUrl.slug).like(term)
            | func.lower(ShortUrl.original_url).like(term)
        )

    # ── Status filter ─────────────────────────────────────────────────────────
    if status == "paused":
        conditions.append(ShortUrl.is_active == False)
    elif status == "active":
        conditions.append(ShortUrl.is_active == True)
        conditions.append(
            (ShortUrl.expires_at == None) | (ShortUrl.expires_at > now)
        )
    elif status == "expired":
        conditions.append(ShortUrl.expires_at != None)
        conditions.append(ShortUrl.expires_at <= now)

    # ── Total count (with filters applied) ────────────────────────────────────
    total = await db.scalar(
        select(func.count(ShortUrl.id)).where(*conditions)
    )

    # ── Main query: URLs + click count + last clicked at ──────────────────────
    rows = await db.execute(
        select(
            ShortUrl,
            func.count(ClickEvent.id).label("click_count"),
            func.max(ClickEvent.timestamp).label("last_clicked_at"),  # ← NEW
        )
        .outerjoin(ClickEvent, ClickEvent.slug_id == ShortUrl.id)
        .where(*conditions)
        .group_by(ShortUrl.id)
        .order_by(ShortUrl.created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    results = rows.all()  # list of (ShortUrl, click_count, last_clicked_at)

    return results, total or 0


async def get_url_by_slug(db: AsyncSession, slug: str) -> ShortUrl | None:
    """Fetch a URL by slug — does NOT filter by is_active intentionally,
    so the redirect handler can show a proper 'paused' message."""
    result = await db.execute(
        select(ShortUrl).where(ShortUrl.slug == slug, ShortUrl.is_deleted == False)
    )
    return result.scalar_one_or_none()


async def get_click_count(db: AsyncSession, slug_id: int) -> int:
    count = await db.scalar(
        select(func.count(ClickEvent.id)).where(ClickEvent.slug_id == slug_id)
    )
    return count or 0


async def soft_delete_url(db: AsyncSession, slug: str, owner: User) -> bool:
    url = await get_url_by_slug(db, slug)
    if not url or url.owner_id != owner.id:
        return False
    url.is_deleted = True
    await db.commit()
    return True


def build_short_url(slug: str) -> str:
    return f"{settings.BASE_URL}/{slug}"