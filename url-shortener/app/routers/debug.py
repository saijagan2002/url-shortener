from fastapi import APIRouter, Query
from app.services.tracker import resolve_country

router = APIRouter()


@router.get("/debug/resolve", tags=["Debug"])
async def resolve_ip(ip: str = Query(..., description="IP address to resolve")):
    """Return the resolved country for an IP (uses the app's GeoIP lookup)."""
    country = await resolve_country(ip)
    return {"ip": ip, "country": country}
