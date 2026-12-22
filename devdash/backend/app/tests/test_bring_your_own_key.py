"""
Tests for: chat with the user's own Anthropic API key and chosen model.
Mocked: the Anthropic client, so no real API calls are made.
"""
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import anthropic
import pytest
from httpx import AsyncClient

from app.models.chat import ChatMessage, ChatSession
from app.services.ai_service import AVAILABLE_MODEL_IDS, DEFAULT_MODEL

pytestmark = pytest.mark.anyio

USER_KEY = "sk-ant-user-owned-key-123"


def make_session(db_session, user) -> str:
    session_id = str(uuid.uuid4())
    db_session.add(ChatSession(id=session_id, user_id=user.id))
    db_session.commit()
    return session_id


def fake_anthropic_client(reply_text: str = "Hello from your key") -> MagicMock:
    """An AsyncAnthropic stand-in whose messages.create returns one text block."""
    text_block = MagicMock(type="text", text=reply_text)
    client = MagicMock()
    client.messages.create = AsyncMock(return_value=MagicMock(content=[text_block]))
    client.__aenter__ = AsyncMock(return_value=client)
    client.__aexit__ = AsyncMock(return_value=False)
    return client


def anthropic_error(error_class):
    # The SDK's constructors need real HTTP objects; the route only checks the
    # type, so an uninitialised instance is enough.
    return error_class.__new__(error_class)


async def test_message_uses_the_users_key_and_chosen_model(authenticated_client: AsyncClient, test_user, db_session):
    session_id = make_session(db_session, test_user)
    client = fake_anthropic_client()

    with patch("app.services.ai_service.AsyncAnthropic", return_value=client) as client_class:
        response = await authenticated_client.post(
            f"/api/v1/chat/sessions/{session_id}/messages",
            json={"message": "Hi", "api_key": f"  {USER_KEY}  ", "model": "claude-haiku-5-5"},
        )

    assert response.status_code == 200
    assert response.json()["data"]["ai_response"]["content"] == "Hello from your key"
    assert client_class.call_args.kwargs["api_key"] == USER_KEY  # trimmed
    assert client.messages.create.call_args.kwargs["model"] == "claude-haiku-5-5"
    # The key is used, never echoed back.
    assert USER_KEY not in response.text


async def test_model_defaults_when_not_given(authenticated_client: AsyncClient, test_user, db_session):
    session_id = make_session(db_session, test_user)
    client = fake_anthropic_client()

    with patch("app.services.ai_service.AsyncAnthropic", return_value=client):
        response = await authenticated_client.post(
            f"/api/v1/chat/sessions/{session_id}/messages",
            json={"message": "Hi", "api_key": USER_KEY},
        )

    assert response.status_code == 200
    assert client.messages.create.call_args.kwargs["model"] == DEFAULT_MODEL


@pytest.mark.parametrize("body", [
    {"message": "Hi"},
    {"message": "Hi", "api_key": ""},
    {"message": "Hi", "api_key": "   "},
])
async def test_message_without_a_key_is_rejected_before_calling_anthropic(
    body, authenticated_client: AsyncClient, test_user, db_session
):
    session_id = make_session(db_session, test_user)

    with patch("app.services.ai_service.AsyncAnthropic") as client_class:
        response = await authenticated_client.post(f"/api/v1/chat/sessions/{session_id}/messages", json=body)

    assert response.status_code == 422
    client_class.assert_not_called()


async def test_unknown_model_is_rejected_before_calling_anthropic(authenticated_client: AsyncClient, test_user, db_session):
    session_id = make_session(db_session, test_user)

    with patch("app.services.ai_service.AsyncAnthropic") as client_class:
        response = await authenticated_client.post(
            f"/api/v1/chat/sessions/{session_id}/messages",
            json={"message": "Hi", "api_key": USER_KEY, "model": "some-expensive-model"},
        )

    assert response.status_code == 422
    assert "Choose one of the available models" in response.text
    client_class.assert_not_called()


@pytest.mark.parametrize("error_class, expected_status", [
    (anthropic.AuthenticationError, 401),
    (anthropic.PermissionDeniedError, 403),
    (anthropic.NotFoundError, 400),
    (anthropic.RateLimitError, 429),
    (anthropic.BadRequestError, 400),
    (anthropic.APITimeoutError, 504),
    (anthropic.InternalServerError, 502),
])
async def test_anthropic_errors_become_clear_responses_and_save_nothing(
    error_class, expected_status, authenticated_client: AsyncClient, test_user, db_session
):
    session_id = make_session(db_session, test_user)
    client = fake_anthropic_client()
    client.messages.create = AsyncMock(side_effect=anthropic_error(error_class))

    with patch("app.services.ai_service.AsyncAnthropic", return_value=client):
        response = await authenticated_client.post(
            f"/api/v1/chat/sessions/{session_id}/messages",
            json={"message": "Hi", "api_key": USER_KEY},
        )

    assert response.status_code == expected_status
    assert USER_KEY not in response.text
    # The user's message isn't left in the history, so they can fix the key and resend.
    assert db_session.query(ChatMessage).filter_by(session_id=session_id).count() == 0


async def test_key_stays_out_of_the_logs_when_the_call_fails_unexpectedly(
    authenticated_client: AsyncClient, test_user, db_session, caplog
):
    # Not an anthropic.APIError, so the route logs it with its full traceback.
    session_id = make_session(db_session, test_user)
    client = fake_anthropic_client()
    client.messages.create = AsyncMock(side_effect=RuntimeError("unexpected failure"))

    with patch("app.services.ai_service.AsyncAnthropic", return_value=client):
        response = await authenticated_client.post(
            f"/api/v1/chat/sessions/{session_id}/messages",
            json={"message": "Hi", "api_key": USER_KEY},
        )

    assert response.status_code == 500
    assert "RuntimeError: unexpected failure" in caplog.text  # the traceback was logged
    assert USER_KEY not in caplog.text
    assert USER_KEY not in response.text


async def test_models_endpoint_lists_the_allowed_models(authenticated_client: AsyncClient):
    response = await authenticated_client.get("/api/v1/chat/models")

    assert response.status_code == 200
    data = response.json()["data"]
    assert {model["id"] for model in data["models"]} == AVAILABLE_MODEL_IDS
    assert data["default"] == DEFAULT_MODEL
