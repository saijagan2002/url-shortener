from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from app.routers import auth, urls, redirect, analytics, debug

limiter = Limiter(key_func=get_remote_address)

app = FastAPI(
    title="Multi-Tenant URL Shortener & Analytics API",
    description="Shorten URLs, track clicks, and view analytics. Built with FastAPI + PostgreSQL + Redis.",
    version="1.0.0",
)

# Allow CORS for development/testing (adjust for production)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# Register routers
app.include_router(auth.router)
app.include_router(urls.router)
app.include_router(analytics.router)
app.include_router(debug.router)
app.include_router(redirect.router)   # Must be last (catches /{slug})


@app.get("/health", tags=["Health"])
async def health():
    return {"status": "ok"}
