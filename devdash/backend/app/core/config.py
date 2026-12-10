from pydantic_settings import BaseSettings, SettingsConfigDict
from functools import lru_cache
import os
from dotenv import load_dotenv
from typing import List, Optional # Make sure List is imported

load_dotenv()

class Settings(BaseSettings):
    API_V1_STR: str = "/api/v1"
    PROJECT_NAME: str = "Developer Dashboard"

    BACKEND_CORS_ORIGINS: List[str] = ["http://localhost:5173"] # Default for local if env var not set

    STACK_EXCHANGE_API_KEY: Optional[str] = None # Or "" if you prefer
    STACK_EXCHANGE_BASE_URL: str = "https://api.stackexchange.com/2.3"
    ANTHROPIC_API_KEY: Optional[str] = None
    SECRET_KEY: str # No default, should always be set from env/Secrets Manager
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    ENVIRONMENT: str = "development"
    DEBUG: bool = False # Default to False for production
    DATABASE_URL: str # No default, should always be set from env/Secrets Manager
    JUDGE0_API_KEY: Optional[str] = None
    USE_MOCK_DATA: bool = True
    # Shared secret that the CDN (CloudFront) injects as the X-Origin-Verify
    # header. When set, requests missing the matching header are rejected so the
    # public Lambda Function URL can only be reached through CloudFront. Unset
    # locally, so local dev is unaffected.
    ORIGIN_SHARED_SECRET: Optional[str] = None

    # Per-client cost controls (see app/core/rate_limit.py). Fixed windows,
    # counted in the database. Set any of these to 0 to switch that window off.
    # Code submissions spend the Judge0 (RapidAPI) quota and are public, so they
    # are limited per client IP.
    SUBMIT_RATE_LIMIT_PER_HOUR: int = 30
    SUBMIT_RATE_LIMIT_PER_DAY: int = 200
    # Chat messages each cost one Claude call and are limited per signed-in user.
    CHAT_RATE_LIMIT_PER_HOUR: int = 20
    CHAT_RATE_LIMIT_PER_DAY: int = 50
    #test deployment




settings = Settings()