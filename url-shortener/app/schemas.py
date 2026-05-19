from datetime import datetime
from pydantic import BaseModel, HttpUrl, EmailStr, field_validator
from typing import Literal
import re


# ── Auth ──────────────────────────────────────────────────────────────────────

class UserCreate(BaseModel):
    email: EmailStr
    password: str


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


# ── URL ───────────────────────────────────────────────────────────────────────

class UrlCreate(BaseModel):
    original_url: HttpUrl
    custom_slug: str | None = None
    expires_at: datetime | None = None

    @field_validator("custom_slug")
    @classmethod
    def validate_slug(cls, v):
        if v and not re.match(r'^[a-zA-Z0-9\-]{3,20}$', v):
            raise ValueError("Slug must be 3–20 alphanumeric characters or hyphens")
        return v


class UrlUpdate(BaseModel):
    original_url: HttpUrl | None = None
    expires_at: datetime | None = None


class UrlResponse(BaseModel):
    slug: str
    original_url: str
    short_url: str
    created_at: datetime
    expires_at: datetime | None
    total_clicks: int = 0
    is_active: bool = True
    last_clicked_at: datetime | None = None     # ← NEW

    model_config = {"from_attributes": True}


class PaginatedUrlResponse(BaseModel):
    items: list[UrlResponse]
    total: int
    page: int
    limit: int
    pages: int


# ── Analytics ─────────────────────────────────────────────────────────────────

class CountryCount(BaseModel):
    country: str
    count: int


class ReferrerCount(BaseModel):
    referrer: str
    count: int


class DailyClick(BaseModel):
    date: str
    clicks: int


class AnalyticsResponse(BaseModel):
    slug: str
    total_clicks: int
    last_7_days: int
    last_30_days: int
    by_country: list[CountryCount]
    by_device: dict[str, int]
    by_referrer: list[ReferrerCount]
    daily_trend: list[DailyClick]