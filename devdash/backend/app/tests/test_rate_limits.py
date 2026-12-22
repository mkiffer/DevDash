"""
Tests for: app/core/rate_limit.py and its use on the submit and chat routes.
Coverage intent: requests under a limit pass and the next one gets 429, separate
clients/users have separate counters, and the client IP cannot be forged with a
leftmost X-Forwarded-For entry.
Not covered here: real Judge0 or Anthropic calls (faked), or Postgres itself
(the upsert runs on SQLite here; the same statement is used on Postgres).
"""
import uuid
from unittest.mock import patch

import pytest
from httpx import AsyncClient
from sqlalchemy.orm import Session
from starlette.requests import Request

from app.auth.utils import create_access_token, get_password_hash
from app.core import config
from app.core.rate_limit import RATE_LIMIT_MESSAGE, get_client_ip
from app.main import app
from app.models.user import User
from app.tests.test_coding_problems import recorded_sleeps, seeded_problem  # noqa: F401

pytestmark = pytest.mark.anyio

SUBMIT_PATH = "/api/v1/coding/problems/two-sum/submit"
SUBMISSION = {"code": "def two_sum(a): return 1", "language": "python"}


@pytest.fixture
def small_submit_limit(monkeypatch):
    monkeypatch.setattr(config.settings, "SUBMIT_RATE_LIMIT_PER_HOUR", 2)
    monkeypatch.setattr(config.settings, "SUBMIT_RATE_LIMIT_PER_DAY", 100)
    return 2


@pytest.fixture
def small_chat_limit(monkeypatch):
    monkeypatch.setattr(config.settings, "CHAT_RATE_LIMIT_PER_HOUR", 0)  # disabled
    monkeypatch.setattr(config.settings, "CHAT_RATE_LIMIT_PER_DAY", 2)
    return 2


async def _submit_from(client_ip: str):
    # httpx's ASGI transport lets us choose the peer address the app sees.
    from httpx import ASGITransport

    transport = ASGITransport(app=app, client=(client_ip, 123))
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.post(SUBMIT_PATH, json=SUBMISSION)


# --- Code submission (public, per IP) ---

async def test_submissions_under_the_limit_pass_and_the_next_is_rejected(
    seeded_problem, recorded_sleeps, small_submit_limit
):
    for _ in range(small_submit_limit):
        response = await _submit_from("198.51.100.1")
        assert response.status_code == 200

    response = await _submit_from("198.51.100.1")
    assert response.status_code == 429
    assert response.json() == {"detail": RATE_LIMIT_MESSAGE}
    assert int(response.headers["retry-after"]) > 0


async def test_rejected_submission_never_reaches_judge0(
    seeded_problem, recorded_sleeps, small_submit_limit, monkeypatch
):
    for _ in range(small_submit_limit):
        await _submit_from("198.51.100.1")

    from app.tests.test_coding_problems import FakeJudge0Client

    def fail_if_called():
        raise AssertionError("Judge0 was called after the limit was hit")

    monkeypatch.setattr(FakeJudge0Client, "on_first_request", fail_if_called)
    response = await _submit_from("198.51.100.1")
    assert response.status_code == 429


async def test_each_client_ip_has_its_own_submission_counter(
    seeded_problem, recorded_sleeps, small_submit_limit
):
    for _ in range(small_submit_limit):
        await _submit_from("198.51.100.1")
    assert (await _submit_from("198.51.100.1")).status_code == 429

    assert (await _submit_from("198.51.100.2")).status_code == 200


async def test_daily_submission_limit_applies_independently(
    seeded_problem, recorded_sleeps, monkeypatch
):
    monkeypatch.setattr(config.settings, "SUBMIT_RATE_LIMIT_PER_HOUR", 0)
    monkeypatch.setattr(config.settings, "SUBMIT_RATE_LIMIT_PER_DAY", 1)

    assert (await _submit_from("198.51.100.1")).status_code == 200
    assert (await _submit_from("198.51.100.1")).status_code == 429


# --- Chat (signed in, per user) ---

def _new_session_id(db_session: Session, user: User) -> str:
    from app.models.chat import ChatSession

    session_id = str(uuid.uuid4())
    db_session.add(ChatSession(id=session_id, user_id=user.id))
    db_session.commit()
    return session_id


@patch("app.services.ai_service.AIService.get_response")
async def test_chat_messages_under_the_limit_pass_and_the_next_is_rejected(
    mock_ai_response, authenticated_client: AsyncClient, test_user, db_session, small_chat_limit
):
    mock_ai_response.return_value = "AI says hi!"
    session_id = _new_session_id(db_session, test_user)
    path = f"/api/v1/chat/sessions/{session_id}/messages"

    for _ in range(small_chat_limit):
        response = await authenticated_client.post(path, json={"message": "hi", "api_key": "sk-ant-test-key"})
        assert response.status_code == 200

    response = await authenticated_client.post(path, json={"message": "hi", "api_key": "sk-ant-test-key"})
    assert response.status_code == 429
    assert response.json() == {"detail": RATE_LIMIT_MESSAGE}
    assert mock_ai_response.call_count == small_chat_limit


@patch("app.services.ai_service.AIService.get_response")
async def test_each_user_has_their_own_chat_counter(
    mock_ai_response, authenticated_client: AsyncClient, test_user, db_session, small_chat_limit
):
    mock_ai_response.return_value = "AI says hi!"
    path = f"/api/v1/chat/sessions/{_new_session_id(db_session, test_user)}/messages"
    for _ in range(small_chat_limit):
        await authenticated_client.post(path, json={"message": "hi", "api_key": "sk-ant-test-key"})
    assert (await authenticated_client.post(path, json={"message": "hi", "api_key": "sk-ant-test-key"})).status_code == 429

    other = User(
        username="otheruser",
        email="other@example.com",
        hashed_password=get_password_hash("otherpassword"),
    )
    db_session.add(other)
    db_session.commit()
    other_path = f"/api/v1/chat/sessions/{_new_session_id(db_session, other)}/messages"

    async with AsyncClient(app=app, base_url="http://test") as other_client:
        other_client.cookies["access_token"] = create_access_token(data={"sub": other.username})
        response = await other_client.post(other_path, json={"message": "hi", "api_key": "sk-ant-test-key"})
    assert response.status_code == 200


# --- Client IP extraction ---

CLOUDFRONT_EDGE_IP = "130.176.1.1"
REAL_CLIENT_IP = "203.0.113.7"


def _lambda_request(x_forwarded_for: str, source_ip: str = CLOUDFRONT_EDGE_IP) -> Request:
    """A request shaped like the scope Mangum builds from an HTTP API v2 event."""
    event = {"version": "2.0", "requestContext": {"http": {"sourceIp": source_ip}}}
    return Request(
        {
            "type": "http",
            "method": "POST",
            "path": SUBMIT_PATH,
            "headers": [(b"x-forwarded-for", x_forwarded_for.encode())],
            "client": (source_ip, 0),
            "aws.event": event,
        }
    )


@pytest.fixture
def origin_guard_on(monkeypatch):
    monkeypatch.setattr(config.settings, "ORIGIN_SHARED_SECRET", "secret")


def test_client_ip_is_the_entry_cloudfront_appended(origin_guard_on):
    assert get_client_ip(_lambda_request(REAL_CLIENT_IP)) == REAL_CLIENT_IP


def test_spoofed_leftmost_forwarded_for_entry_is_ignored(origin_guard_on):
    request = _lambda_request(f"1.2.3.4, 5.6.7.8, {REAL_CLIENT_IP}")
    assert get_client_ip(request) == REAL_CLIENT_IP


def test_edge_ip_appended_by_api_gateway_is_skipped(origin_guard_on):
    request = _lambda_request(f"1.2.3.4, {REAL_CLIENT_IP}, {CLOUDFRONT_EDGE_IP}")
    assert get_client_ip(request) == REAL_CLIENT_IP


def test_forwarded_for_is_ignored_when_origin_guard_is_off(monkeypatch):
    # Without the guard the API Gateway URL is reachable directly, so the whole
    # header could be forged; fall back to the TCP peer.
    monkeypatch.setattr(config.settings, "ORIGIN_SHARED_SECRET", None)
    request = _lambda_request(REAL_CLIENT_IP, source_ip="192.0.2.50")
    assert get_client_ip(request) == "192.0.2.50"


def test_forwarded_for_is_ignored_outside_lambda(origin_guard_on):
    request = Request(
        {
            "type": "http",
            "method": "POST",
            "path": SUBMIT_PATH,
            "headers": [(b"x-forwarded-for", b"1.2.3.4")],
            "client": ("192.0.2.50", 0),
        }
    )
    assert get_client_ip(request) == "192.0.2.50"


async def test_forged_forwarded_for_does_not_reset_the_submission_counter(
    seeded_problem, recorded_sleeps, small_submit_limit
):
    # End to end, outside Lambda: changing X-Forwarded-For must not give a
    # client a fresh counter.
    from httpx import ASGITransport

    transport = ASGITransport(app=app, client=("198.51.100.9", 123))
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        for _ in range(small_submit_limit):
            await client.post(SUBMIT_PATH, json=SUBMISSION, headers={"x-forwarded-for": "10.0.0.1"})
        response = await client.post(
            SUBMIT_PATH, json=SUBMISSION, headers={"x-forwarded-for": "10.0.0.2"}
        )
    assert response.status_code == 429
