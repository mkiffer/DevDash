"""Tests for the CORS settings in main.py: explicit methods and headers, not "*"."""
import pytest
from httpx import AsyncClient

from app.main import app
from app.core.config import settings

ALLOWED_ORIGIN = settings.BACKEND_CORS_ORIGINS[0]


def preflight_headers(method: str, request_headers: str = "content-type") -> dict:
    return {
        "Origin": ALLOWED_ORIGIN,
        "Access-Control-Request-Method": method,
        "Access-Control-Request-Headers": request_headers,
    }


@pytest.mark.anyio
@pytest.mark.parametrize("method", ["GET", "POST", "DELETE"])
async def test_preflight_allows_methods_the_api_uses(method):
    async with AsyncClient(app=app, base_url="http://test") as client:
        response = await client.options("/api/v1/chat/sessions", headers=preflight_headers(method))
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == ALLOWED_ORIGIN
    assert response.headers["access-control-allow-credentials"] == "true"


@pytest.mark.anyio
@pytest.mark.parametrize("method", ["PUT", "PATCH"])
async def test_preflight_rejects_methods_the_api_does_not_use(method):
    async with AsyncClient(app=app, base_url="http://test") as client:
        response = await client.options("/api/v1/chat/sessions", headers=preflight_headers(method))
    assert response.status_code == 400


@pytest.mark.anyio
async def test_preflight_rejects_unlisted_headers():
    async with AsyncClient(app=app, base_url="http://test") as client:
        response = await client.options(
            "/api/v1/chat/sessions",
            headers=preflight_headers("POST", "content-type, x-custom-header"),
        )
    assert response.status_code == 400


@pytest.mark.anyio
async def test_preflight_rejects_unknown_origin():
    headers = preflight_headers("GET")
    headers["Origin"] = "https://evil.example"
    async with AsyncClient(app=app, base_url="http://test") as client:
        response = await client.options("/api/v1/chat/sessions", headers=headers)
    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers
