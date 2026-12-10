# app/routes/auth.py
from fastapi import APIRouter, Depends, HTTPException, status, Response
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session
from datetime import timedelta
from pydantic import BaseModel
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


class UserCreate(BaseModel):
    email: str
    username: str
    password: str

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
    db_user = db.query(User).filter(User.email == user.email).first()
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
