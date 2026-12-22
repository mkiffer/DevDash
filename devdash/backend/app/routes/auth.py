# app/routes/auth.py
from fastapi import APIRouter, Depends, HTTPException, status, Response
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import func
from sqlalchemy.orm import Session
from datetime import timedelta
import re
from pydantic import BaseModel, EmailStr, ValidationError, field_validator
from pydantic_core import PydanticCustomError
from app.core.config import settings
from app.database.session import get_db
from app.models.user import User
from app.dependencies import get_current_user
from app.auth.utils import (
    verify_password, 
    get_password_hash, 
    create_access_token, 
    ACCESS_TOKEN_EXPIRE_MINUTES
)
import logging

router = APIRouter()
logger = logging.getLogger(__name__)


PASSWORD_MIN_LENGTH = 8
# bcrypt only uses the first 72 bytes of a password and silently ignores the
# rest, so anything longer would give users a false sense of strength (and two
# passwords sharing a 72-byte prefix would both work). Reject instead.
PASSWORD_MAX_BYTES = 72
USERNAME_MIN_LENGTH = 3
USERNAME_MAX_LENGTH = 32
USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9_.-]+$")


class UserCreate(BaseModel):
    '''Registration payload. Rules apply to new sign-ups only; login is
    untouched so accounts created before these rules can still sign in.

    Errors are raised as PydanticCustomError so the 422 `msg` is a plain
    sentence the frontend can show as-is (no "Value error, " prefix).'''
    email: EmailStr
    username: str
    password: str

    @field_validator("email", mode="wrap")
    @classmethod
    def normalise_email(cls, value, handler):
        if isinstance(value, str):
            value = value.strip()
        try:
            email = handler(value)
        except ValidationError:
            raise PydanticCustomError("email_invalid", "Enter a valid email address")
        # Login is by username, so lowercasing only affects how the address
        # is stored and the duplicate check below (which is case-insensitive).
        return email.lower()

    @field_validator("username")
    @classmethod
    def check_username(cls, value: str) -> str:
        if not USERNAME_MIN_LENGTH <= len(value) <= USERNAME_MAX_LENGTH:
            raise PydanticCustomError(
                "username_length",
                "Username must be between {min} and {max} characters",
                {"min": USERNAME_MIN_LENGTH, "max": USERNAME_MAX_LENGTH},
            )
        if not USERNAME_PATTERN.match(value):
            raise PydanticCustomError(
                "username_chars",
                "Username may only contain letters, numbers, dots, hyphens and underscores",
            )
        return value

    @field_validator("password")
    @classmethod
    def check_password(cls, value: str) -> str:
        if len(value) < PASSWORD_MIN_LENGTH:
            raise PydanticCustomError(
                "password_too_short",
                "Password must be at least {min} characters",
                {"min": PASSWORD_MIN_LENGTH},
            )
        if len(value.encode("utf-8")) > PASSWORD_MAX_BYTES:
            raise PydanticCustomError(
                "password_too_long",
                "Password must be at most {max} bytes (about {max} characters, fewer if it uses emoji or accented letters)",
                {"max": PASSWORD_MAX_BYTES},
            )
        return value

class Token(BaseModel):
    access_token: str
    token_type: str

class UserOut(BaseModel):
    username: str
    email: str

def get_cookie_settings():
    '''Return cookie settings based on environment'''
    is_production = settings.ENVIRONMENT == "production"
    return {
            "httponly": True,
            "secure": is_production,
            "samesite": "none" if is_production else "lax",
            "path" : "/",
            }
# Register new user
@router.post("/register")
def register_user(response: Response, user: UserCreate, db: Session = Depends(get_db)):
    # Check if user exists
    # Case-insensitive so older rows stored with mixed case still count.
    db_user = db.query(User).filter(func.lower(User.email) == user.email).first()
    if db_user:
        raise HTTPException(status_code=400, detail="Email already registered")
    
    db_user = db.query(User).filter(User.username == user.username).first()
    if db_user:
        raise HTTPException(status_code=400, detail="Username already taken")
    
    # Create new user
    hashed_password = get_password_hash(user.password)
    db_user = User(
        email=user.email,
        username=user.username,
        hashed_password=hashed_password
    )
    db.add(db_user)
    db.commit()
    db.refresh(db_user)
    
        # Create a token
    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": user.username}, # or user.email
        expires_delta=access_token_expires
    )
    
    cookie_settings = get_cookie_settings()
    logger.debug("Cookie settings: %s", cookie_settings)
    # Set the token in a secure, HttpOnly cookie
    response.set_cookie(
        key="access_token", 
        value=access_token, 
        **cookie_settings
        )

    # Return the newly created user object (or a success message)
    # This can be useful for the frontend to have user info immediately
    return {"username": user.username, "email": user.email}

# Login endpoint
@router.post("/token")
def login_for_access_token(
    response: Response,
    form_data: OAuth2PasswordRequestForm = Depends(), 
    db: Session = Depends(get_db)):

    user = db.query(User).filter(User.username == form_data.username).first()
    if not user or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": user.username},
        expires_delta=access_token_expires
    )
    cookie_settings = get_cookie_settings()
    logger.debug("Cookie settings: %s", cookie_settings)
    response.set_cookie(
        key="access_token",
        value=access_token,
        **cookie_settings
        )

    return {"message": "Login Successful"}

@router.post("/logout")
def logout(response: Response):
    # delete_cookie must echo the attributes the cookie was set with, otherwise
    # browsers won't clear a Secure; SameSite=None cookie in production.
    cookie_settings = get_cookie_settings()
    response.delete_cookie(
        "access_token",
        path=cookie_settings["path"],
        samesite=cookie_settings["samesite"],
        secure=cookie_settings["secure"],
    )
    return {"message": "Logout successful"}


# Get current user info
@router.get("/me", response_model=UserOut)
async def read_users_me(current_user: User = Depends(get_current_user)):
    return {
        "username": current_user.username,
        "email": current_user.email
    }
