"""
Per-client cost controls for the endpoints that spend money on third parties.

Counters live in the database (Neon in production) because the API runs on many
Lambda containers at once, each with its own memory, so an in-process counter
would only ever see a fraction of the traffic. Each request does one atomic
upsert per window ("insert with hits=1, or add 1 if the row exists") and reads
the new value back in the same statement, so concurrent requests cannot both
see a stale count.

Windows are fixed (aligned to the hour / UTC day), which is simple and cheap.
The trade-off is that a client can make up to twice the hourly limit across a
window boundary; that is fine for a cost cap.
"""
import ipaddress
import time
from datetime import datetime, timezone

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database.session import get_db
from app.dependencies import get_current_user
from app.models.rate_limit import RateLimitCounter
from app.models.user import User

HOUR_SECONDS = 3600
DAY_SECONDS = 86400

RATE_LIMIT_MESSAGE = "Too many requests. Please try again later."


def get_client_ip(request: Request) -> str:
    """
    The client IP to key public rate limits on.

    In production the path is Browser -> CloudFront -> API Gateway (HTTP API)
    -> Lambda (Mangum). Mangum sets request.client from the event's
    requestContext.http.sourceIp, which is the TCP peer API Gateway saw: a
    CloudFront edge server, not the browser. The browser's address is in
    X-Forwarded-For, but only the entry CloudFront appended can be trusted.
    CloudFront appends the viewer IP to whatever X-Forwarded-For the client
    sent, so anything to the LEFT of that is client-supplied and may be forged.
    API Gateway may in turn append its own peer (the edge IP, equal to
    sourceIp), so we drop trailing entries equal to sourceIp and take the
    rightmost remaining entry.

    That reasoning only holds if every request really came through CloudFront.
    The X-Origin-Verify guard in app/main.py enforces that when
    ORIGIN_SHARED_SECRET is set, so X-Forwarded-For is only used when we are
    behind API Gateway ("aws.event" is in the scope) AND the guard is on.
    Otherwise (local dev, tests, or a misconfigured deploy) the header is
    ignored and the direct peer is used, which fails safe: a forged header can
    never buy a fresh counter.
    """
    peer = request.client.host if request.client else None

    behind_cloudfront = "aws.event" in request.scope and bool(settings.ORIGIN_SHARED_SECRET)
    if behind_cloudfront:
        forwarded = [
            entry.strip()
            for entry in request.headers.get("x-forwarded-for", "").split(",")
            if entry.strip()
        ]
        while forwarded and forwarded[-1] == peer:
            forwarded.pop()
        if forwarded and _is_ip(forwarded[-1]):
            return forwarded[-1]

    return peer or "unknown"


def _is_ip(value: str) -> bool:
    try:
        ipaddress.ip_address(value)
        return True
    except ValueError:
        return False


def _window_start(now: float, window_seconds: int) -> datetime:
    start = int(now) - int(now) % window_seconds
    return datetime.fromtimestamp(start, tz=timezone.utc).replace(tzinfo=None)


def _increment(db: Session, bucket: str, subject: str, window_start: datetime) -> int:
    """Atomically add one hit to a counter row and return the new total."""
    dialect = db.get_bind().dialect.name
    if dialect == "postgresql":
        from sqlalchemy.dialects.postgresql import insert
    elif dialect == "sqlite":
        from sqlalchemy.dialects.sqlite import insert
    else:  # pragma: no cover - only Postgres (prod) and SQLite (tests) are used
        raise RuntimeError(f"Rate limiting does not support the {dialect} dialect")

    statement = (
        insert(RateLimitCounter)
        .values(bucket=bucket, subject=subject, window_start=window_start, hits=1)
        .on_conflict_do_update(
            index_elements=["bucket", "subject", "window_start"],
            set_={"hits": RateLimitCounter.hits + 1},
        )
        .returning(RateLimitCounter.hits)
    )
    return db.execute(statement).scalar_one()


def enforce_rate_limit(db: Session, name: str, subject: str, limits: dict[int, int]) -> None:
    """
    Count this request against each window in `limits` ({window_seconds: max})
    and raise 429 if any of them is now over its limit. A limit of 0 disables
    that window. Rejected requests are counted too, so hammering past the limit
    does not reset anything; the window simply has to run out.
    """
    now = time.time()
    retry_after = 0
    for window_seconds, limit in limits.items():
        if limit <= 0:
            continue
        window_start = _window_start(now, window_seconds)
        hits = _increment(db, f"{name}:{window_seconds}", subject, window_start)
        if hits > limit:
            seconds_left = window_seconds - int(now) % window_seconds
            retry_after = max(retry_after, seconds_left)
    # Commit straight away so the count is visible to other containers and is
    # not lost if the route itself later rolls back.
    db.commit()

    if retry_after:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=RATE_LIMIT_MESSAGE,
            headers={"Retry-After": str(retry_after)},
        )


# Both dependencies are async (like the routes they guard) so they use the
# request's DB session on the same thread as the route, rather than FastAPI's
# threadpool.
async def limit_code_submissions(request: Request, db: Session = Depends(get_db)) -> None:
    """FastAPI dependency: per-IP limit on the public Judge0 submit endpoint."""
    enforce_rate_limit(
        db,
        "submit",
        get_client_ip(request),
        {
            HOUR_SECONDS: settings.SUBMIT_RATE_LIMIT_PER_HOUR,
            DAY_SECONDS: settings.SUBMIT_RATE_LIMIT_PER_DAY,
        },
    )


async def limit_chat_messages(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> None:
    """FastAPI dependency: per-user limit on messages that call Claude."""
    enforce_rate_limit(
        db,
        "chat",
        f"user:{user.id}",
        {
            HOUR_SECONDS: settings.CHAT_RATE_LIMIT_PER_HOUR,
            DAY_SECONDS: settings.CHAT_RATE_LIMIT_PER_DAY,
        },
    )
