"""
Tests for: error responses across the chat, coding and Stack Overflow routes,
plus the global unhandled-exception handler in app/main.py.
Coverage intent: unexpected internal errors keep their status code, never put
the exception text in the response body, and are logged server-side with the
traceback. Deliberate 4xx messages (e.g. "problem not found") stay specific.
"""
import logging
import uuid

import httpx
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.main import app, GENERIC_SERVER_ERROR_DETAIL
from app.models.chat import ChatSession
from app.models.codingproblem import CodingProblem
from app.models.user import User
from app.routes import chat, coding_problems, stack_overflow

pytestmark = pytest.mark.anyio

# Looks like something that must never reach a client.
SECRET_MESSAGE = "db password=hunter2 at internal-host:5432"


def _client() -> AsyncClient:
    # raise_app_exceptions=False so the test sees the 500 the browser would get,
    # rather than the exception being re-raised into the test.
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    return AsyncClient(transport=transport, base_url="http://test")


def _assert_logged(caplog, secret: str = SECRET_MESSAGE):
    logged = [
        record for record in caplog.records
        if record.levelno >= logging.ERROR and record.exc_info and secret in str(record.exc_info[1])
    ]
    assert logged, "Expected the internal exception to be logged with its traceback"


@pytest.fixture(autouse=True)
def clear_overrides():
    yield
    app.dependency_overrides.clear()


@pytest.fixture
def seeded_problem(db_session: Session) -> CodingProblem:
    problem = CodingProblem(
        title="Two Sum",
        slug="two-sum",
        difficulty="Easy",
        description="Find two numbers that add up to the target.",
        example_cases=[{"input": {"a": 1}, "output": 1}],
        test_cases=[{"input": {"a": 1}, "output": 1}],
        starter_code={"python": "def two_sum(a): pass"},
        example_input="a",
    )
    db_session.add(problem)
    db_session.commit()

    def get_test_db():
        yield db_session

    app.dependency_overrides[get_db] = get_test_db
    return problem


# --- Chat -------------------------------------------------------------------

async def test_chat_message_failure_hides_internal_error(
    authenticated_client: AsyncClient, test_user: User, db_session, monkeypatch, caplog
):
    async def explode(*args, **kwargs):
        raise RuntimeError(SECRET_MESSAGE)

    # Patched on the class: undoing a patch on the shared instance would leave the
    # real method set on it, hiding class-level patches made by later tests.
    monkeypatch.setattr(chat.AIService, "get_response", explode)
    session_id = str(uuid.uuid4())
    db_session.add(ChatSession(id=session_id, user_id=test_user.id))
    db_session.commit()

    response = await authenticated_client.post(
        f"/api/v1/chat/sessions/{session_id}/messages", json={"message": "hi", "api_key": "sk-ant-test-key"}
    )

    assert response.status_code == 500
    assert SECRET_MESSAGE not in response.text
    assert response.json()["detail"] == "Something went wrong sending your message"
    _assert_logged(caplog)


async def test_chat_create_session_failure_hides_internal_error(
    authenticated_client: AsyncClient, db_session, monkeypatch, caplog
):
    def explode():
        raise RuntimeError(SECRET_MESSAGE)

    monkeypatch.setattr(db_session, "commit", explode)

    response = await authenticated_client.post("/api/v1/chat/sessions")

    assert response.status_code == 500
    assert SECRET_MESSAGE not in response.text
    _assert_logged(caplog)


# --- Coding submit ----------------------------------------------------------

class ExplodingJudge0Client:
    def __init__(self, *args, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exception_details):
        return False

    async def post(self, *args, **kwargs):
        raise RuntimeError(SECRET_MESSAGE)


async def test_code_submit_failure_hides_internal_error(seeded_problem, monkeypatch, caplog):
    monkeypatch.setattr(coding_problems, "AsyncClient", ExplodingJudge0Client)

    async with _client() as client:
        response = await client.post(
            "/api/v1/coding/problems/two-sum/submit",
            json={"code": "def two_sum(a): return 1", "language": "python"},
        )

    assert response.status_code == 500
    assert SECRET_MESSAGE not in response.text
    _assert_logged(caplog)


async def test_code_submit_keeps_deliberate_not_found_message(seeded_problem):
    async with _client() as client:
        response = await client.post(
            "/api/v1/coding/problems/missing/submit",
            json={"code": "x", "language": "python"},
        )

    assert response.status_code == 404
    assert response.json()["detail"] == "problem not found"


# --- Stack Overflow ---------------------------------------------------------

async def test_stackoverflow_unexpected_failure_hides_internal_error(monkeypatch, caplog):
    async def explode(*args, **kwargs):
        raise RuntimeError(SECRET_MESSAGE)

    monkeypatch.setattr(httpx.AsyncClient, "get", explode)

    async with _client() as client:
        # .request rather than .get: AsyncClient.get is patched for the route's client.
        response = await client.request(
            "GET", "/api/v1/stackoverflow/search", params={"query": "python"}
        )

    assert response.status_code == 500
    assert SECRET_MESSAGE not in response.text
    _assert_logged(caplog)


async def test_stackoverflow_connection_error_hides_url_with_key(monkeypatch, caplog):
    caplog.set_level(logging.DEBUG, logger="app")
    leaked_url = "https://api.stackexchange.com/2.3/search?key=SECRET_API_KEY"

    async def explode(*args, **kwargs):
        raise httpx.ConnectError(f"connection refused for {leaked_url}")

    monkeypatch.setattr(httpx.AsyncClient, "get", explode)

    async with _client() as client:
        # .request rather than .get: AsyncClient.get is patched for the route's client.
        response = await client.request(
            "GET", "/api/v1/stackoverflow/search", params={"query": "python"}
        )

    assert response.status_code == 503
    assert "SECRET_API_KEY" not in response.text
    assert "SECRET_API_KEY" not in caplog.text
    assert "ConnectError: connection refused" in caplog.text


async def test_stackoverflow_upstream_error_keeps_key_out_of_logs(monkeypatch, caplog):
    # Real keys contain characters that httpx may percent-encode in the URL.
    monkeypatch.setattr(stack_overflow, "STACK_EXCHANGE_API_KEY", "SECRET_API_KEY((")
    caplog.set_level(logging.DEBUG, logger="app")

    async def reject(self, url, params=None, **kwargs):
        # raise_for_status() puts this request's full URL in the exception text.
        return httpx.Response(
            400, text="bad request", request=httpx.Request("GET", url, params=params)
        )

    monkeypatch.setattr(httpx.AsyncClient, "get", reject)

    async with _client() as client:
        response = await client.request(
            "GET", "/api/v1/stackoverflow/search", params={"query": "python"}
        )

    assert response.status_code == 400
    assert "SECRET_API_KEY" not in response.text
    assert "SECRET_API_KEY" not in caplog.text
    assert "Stack Exchange API returned 400: bad request" in caplog.text
    assert "Making request to" in caplog.text


# --- Global handler ---------------------------------------------------------

class ExplodingSession:
    def query(self, *args, **kwargs):
        raise RuntimeError(SECRET_MESSAGE)

    def close(self):
        pass


async def test_global_handler_returns_generic_500(caplog):
    # GET /coding/problems has no try/except, so this exception is unhandled.
    def get_exploding_db():
        yield ExplodingSession()

    app.dependency_overrides[get_db] = get_exploding_db

    async with _client() as client:
        response = await client.get("/api/v1/coding/problems")

    assert response.status_code == 500
    assert response.json() == {"detail": GENERIC_SERVER_ERROR_DETAIL}
    assert SECRET_MESSAGE not in response.text
    _assert_logged(caplog)
