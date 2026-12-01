"""Counters that forget themselves, kept in Redis (decision 026).

The fast path for sign-in rate limits: checked before the database is touched, so a
flood of blocked attempts costs the database nothing. If Redis can't be reached, the
functions raise `LimiterUnavailable` and the caller counts in the database instead.
After a failure we skip Redis for a short while, so a dead Redis adds no delay to
every sign-in.
"""

import logging
import time

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.config import get_settings

log = logging.getLogger(__name__)

_TIMEOUT_SECONDS = 0.3  # Redis answers in about a millisecond; anything slower is down
_SKIP_AFTER_FAILURE_SECONDS = 30

_client: Redis | None = None
_skip_until = 0.0


class LimiterUnavailable(Exception):
    """Redis isn't configured or didn't answer: count somewhere else."""


def _redis() -> Redis:
    global _client
    url = get_settings().redis_url
    if url is None or time.monotonic() < _skip_until:
        raise LimiterUnavailable
    if _client is None:
        _client = Redis.from_url(
            url, socket_connect_timeout=_TIMEOUT_SECONDS, socket_timeout=_TIMEOUT_SECONDS
        )
    return _client


def _down(error: Exception) -> LimiterUnavailable:
    global _skip_until
    _skip_until = time.monotonic() + _SKIP_AFTER_FAILURE_SECONDS
    # No keys in the log: they're built from emails and IPs.
    log.warning("Rate-limit store unavailable (%s); counting in the database", type(error).__name__)
    return LimiterUnavailable()


async def counts(*keys: str) -> list[int]:
    """The current count for each key (0 when absent or expired)."""
    try:
        values = await _redis().mget(keys)
    except RedisError as error:
        raise _down(error) from error
    return [int(value or 0) for value in values]


async def hit(window_seconds: int, *keys: str) -> None:
    """Add one to each key. The first hit starts its timer; later hits don't extend it,
    so a window really ends `window_seconds` after the first try."""
    try:
        async with _redis().pipeline(transaction=True) as pipe:
            for key in keys:
                pipe.incr(key)
                pipe.expire(key, window_seconds, nx=True)
            await pipe.execute()
    except RedisError as error:
        raise _down(error) from error


async def clear(*keys: str) -> None:
    try:
        await _redis().delete(*keys)
    except RedisError as error:
        raise _down(error) from error


def reset_for_tests() -> None:
    """Forget the client and the skip timer (settings change between tests)."""
    global _client, _skip_until
    _client = None
    _skip_until = 0.0
