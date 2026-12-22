from sqlalchemy import Column, DateTime, Integer, String

from app.models.base import Base


class RateLimitCounter(Base):
    """
    One row per (bucket, subject, fixed time window), holding how many requests
    that subject has made in that window. Lives in the database rather than in
    memory because many Lambda containers serve requests at once.
    """
    __tablename__ = "rate_limit_counters"

    # e.g. "submit:hour" or "chat:day"
    bucket = Column(String(32), primary_key=True)
    # The client IP for public endpoints, or "user:<id>" for signed-in ones.
    subject = Column(String(255), primary_key=True)
    # Start of the window, naive UTC, aligned to the window length.
    window_start = Column(DateTime, primary_key=True)
    hits = Column(Integer, nullable=False, default=0)
