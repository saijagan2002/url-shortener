"""
Integration tests for the URL Shortener API.
Run with: pytest tests/ -v
"""
import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from app.main import app
from app.database import Base, get_db

TEST_DB_URL = "sqlite+aiosqlite:///./test.db"


@pytest.fixture(scope="session")
def anyio_backend():
    return "asyncio"


@pytest_asyncio.fixture(scope="function")
async def client():
    engine = create_async_engine(TEST_DB_URL, echo=False)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async def override_get_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()
    app.dependency_overrides.clear()


# ── Tests ─────────────────────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_health(client):
    r = await client.get("/health")
    assert r.status_code == 200


@pytest.mark.anyio
async def test_register(client):
    r = await client.post("/auth/register", json={"email": "test@test.com", "password": "pass123"})
    assert r.status_code == 201


@pytest.mark.anyio
async def test_duplicate_register(client):
    await client.post("/auth/register", json={"email": "dup@test.com", "password": "pass"})
    r = await client.post("/auth/register", json={"email": "dup@test.com", "password": "pass"})
    assert r.status_code == 400


@pytest.mark.anyio
async def test_login(client):
    await client.post("/auth/register", json={"email": "user@test.com", "password": "mypass"})
    r = await client.post("/auth/login", json={"email": "user@test.com", "password": "mypass"})
    assert r.status_code == 200
    assert "access_token" in r.json()


@pytest.mark.anyio
async def test_create_and_list_url(client):
    await client.post("/auth/register", json={"email": "a@a.com", "password": "pw"})
    login = await client.post("/auth/login", json={"email": "a@a.com", "password": "pw"})
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    r = await client.post("/urls", json={"original_url": "https://example.com"}, headers=headers)
    assert r.status_code == 201
    assert "slug" in r.json()

    r2 = await client.get("/urls", headers=headers)
    assert r2.status_code == 200
    assert len(r2.json()) == 1


@pytest.mark.anyio
async def test_invalid_custom_slug(client):
    await client.post("/auth/register", json={"email": "b@b.com", "password": "pw"})
    login = await client.post("/auth/login", json={"email": "b@b.com", "password": "pw"})
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    r = await client.post("/urls", json={"original_url": "https://x.com", "custom_slug": "ab"}, headers=headers)
    assert r.status_code == 422  # too short
