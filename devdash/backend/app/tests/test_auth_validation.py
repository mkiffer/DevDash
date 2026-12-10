"""Tests for registration input validation (email, username, password rules).

Login must keep working for accounts created before these rules existed, so
validation only runs on /auth/register.
"""
import pytest
from httpx import AsyncClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from app.database.session import get_db
from app.models.base import Base
from app.models.user import User
from app.auth.utils import get_password_hash, verify_password

REGISTER = "/api/v1/auth/register"
LOGIN = "/api/v1/auth/token"


# /register and /token are sync endpoints, so FastAPI runs them in a worker
# thread. conftest's in-memory engine hands each thread its own (empty)
# connection; StaticPool shares one connection so the tables are visible.
_engine = create_engine(
    "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
)
_Session = sessionmaker(autocommit=False, autoflush=False, bind=_engine)


@pytest.fixture
def db_session():
    Base.metadata.create_all(bind=_engine)
    db = _Session()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=_engine)


@pytest.fixture
def test_user(db_session):
    user = User(
        username="testuser",
        email="test@example.com",
        hashed_password=get_password_hash("testpassword"),
    )
    db_session.add(user)
    db_session.commit()
    return user


@pytest.fixture
async def client(db_session):
    def get_test_db():
        yield db_session

    app.dependency_overrides[get_db] = get_test_db
    async with AsyncClient(app=app, base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()


def payload(**overrides):
    data = {"email": "new@example.com", "username": "newuser", "password": "correct-horse"}
    data.update(overrides)
    return data


def error_messages(response):
    assert response.status_code == 422
    return [err["msg"] for err in response.json()["detail"]]


async def test_valid_registration(client, db_session):
    response = await client.post(REGISTER, json=payload())
    assert response.status_code == 200
    assert response.json() == {"username": "newuser", "email": "new@example.com"}
    assert "access_token" in response.cookies


async def test_email_is_trimmed_and_lowercased(client, db_session):
    response = await client.post(REGISTER, json=payload(email="  New.User@Example.COM "))
    assert response.status_code == 200
    stored = db_session.query(User).filter(User.username == "newuser").one()
    assert stored.email == "new.user@example.com"


async def test_duplicate_email_check_ignores_case(client, test_user):
    # test_user is stored as test@example.com
    response = await client.post(REGISTER, json=payload(email="TEST@example.com"))
    assert response.status_code == 400
    assert response.json()["detail"] == "Email already registered"


@pytest.mark.parametrize("email", ["not-an-email", "missing@tld", "@example.com", "a b@example.com", ""])
async def test_bad_email_rejected(client, email):
    response = await client.post(REGISTER, json=payload(email=email))
    assert error_messages(response) == ["Enter a valid email address"]


async def test_short_password_rejected(client):
    response = await client.post(REGISTER, json=payload(password="short7!"))
    assert error_messages(response) == ["Password must be at least 8 characters"]


async def test_password_of_exactly_72_bytes_accepted(client, db_session):
    password = "a" * 72
    response = await client.post(REGISTER, json=payload(password=password))
    assert response.status_code == 200
    stored = db_session.query(User).filter(User.username == "newuser").one()
    assert verify_password(password, stored.hashed_password)


@pytest.mark.parametrize(
    "password",
    [
        "a" * 73,
        # 25 characters but 75 bytes: the limit is bytes, not characters.
        "é" * 37 + "a",
        "\U0001F600" * 19,
    ],
)
async def test_password_over_72_bytes_rejected(client, password):
    assert len(password.encode("utf-8")) > 72
    response = await client.post(REGISTER, json=payload(password=password))
    assert error_messages(response)[0].startswith("Password must be at most 72 bytes")


@pytest.mark.parametrize(
    "username, expected",
    [
        ("ab", "Username must be between 3 and 32 characters"),
        ("x" * 33, "Username must be between 3 and 32 characters"),
        ("has space", "Username may only contain letters, numbers, dots, hyphens and underscores"),
        ("bad<script>", "Username may only contain letters, numbers, dots, hyphens and underscores"),
    ],
)
async def test_bad_username_rejected(client, username, expected):
    response = await client.post(REGISTER, json=payload(username=username))
    assert error_messages(response) == [expected]


async def test_multiple_errors_reported_together(client):
    response = await client.post(REGISTER, json={"email": "nope", "username": "ok_name", "password": "x"})
    assert error_messages(response) == [
        "Enter a valid email address",
        "Password must be at least 8 characters",
    ]


async def test_existing_user_with_legacy_credentials_can_still_log_in(client, db_session):
    # Created before validation existed: short password, username and email
    # that would all be rejected by /register today.
    legacy = User(
        username="old user",
        email="Legacy@Example.com",
        hashed_password=get_password_hash("pw"),
    )
    db_session.add(legacy)
    db_session.commit()

    response = await client.post(LOGIN, data={"username": "old user", "password": "pw"})
    assert response.status_code == 200
    assert "access_token" in response.cookies


async def test_registered_user_can_log_in(client):
    assert (await client.post(REGISTER, json=payload())).status_code == 200
    response = await client.post(LOGIN, data={"username": "newuser", "password": "correct-horse"})
    assert response.status_code == 200
