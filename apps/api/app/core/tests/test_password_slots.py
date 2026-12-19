"""Password checks under load (decision 067): never on the event loop, only a few at
once, and a quick 429 for the rest."""

import asyncio
import time

import pytest

from app.core import security
from app.core.errors import AppError


@pytest.fixture
def slow_hash(monkeypatch: pytest.MonkeyPatch) -> None:
    """Argon2 replaced by a 0.3 s blocking sleep: the same shape, a known length."""

    def verify(password_hash: str | None, password: str) -> bool:
        time.sleep(0.3)
        return password == "right"

    monkeypatch.setattr(security, "verify_password", verify)
    monkeypatch.setattr(security, "PASSWORD_SLOTS", 2)
    monkeypatch.setattr(security, "PASSWORD_SLOT_WAIT_SECONDS", 0.1)


@pytest.mark.usefixtures("slow_hash")
def test_the_event_loop_stays_free_while_a_password_is_checked() -> None:
    async def scenario() -> int:
        ticks = 0

        async def heartbeat() -> None:
            nonlocal ticks
            while True:
                await asyncio.sleep(0.01)
                ticks += 1

        beat = asyncio.create_task(heartbeat())
        assert await security.check_password("hash", "right") is True
        beat.cancel()
        return ticks

    # On the loop, a 0.3 s check would allow 0 ticks; off it, about 30.
    assert asyncio.run(scenario()) >= 10


@pytest.mark.usefixtures("slow_hash")
def test_when_every_slot_is_busy_the_rest_get_a_quick_429() -> None:
    async def scenario() -> tuple[list[bool | BaseException], float]:
        started = time.monotonic()
        results = await asyncio.gather(
            *(security.check_password("hash", "right") for _ in range(6)),
            return_exceptions=True,
        )
        return results, time.monotonic() - started

    results, took = asyncio.run(scenario())
    served = [r for r in results if r is True]
    refused = [r for r in results if isinstance(r, AppError)]
    assert len(served) == 2  # the two slots
    assert len(refused) == 4
    assert all(e.status_code == 429 and e.code == "sign_in_busy" for e in refused)
    assert took < 1.0  # refused within the short wait, not after a queue


@pytest.mark.usefixtures("slow_hash")
def test_a_slot_already_held_is_not_asked_for_again(monkeypatch: pytest.MonkeyPatch) -> None:
    async def scenario() -> bool:
        async with security.password_slot():
            # With one slot and no re-entry this would wait for itself, then 429.
            return await security.check_password("hash", "right")

    monkeypatch.setattr(security, "PASSWORD_SLOTS", 1)
    assert asyncio.run(scenario()) is True


def test_real_argon2_still_tells_right_from_wrong() -> None:
    stored = security.hash_password("a long sentence for a password")
    assert asyncio.run(security.check_password(stored, "a long sentence for a password"))
    assert not asyncio.run(security.check_password(stored, "wrong"))
    assert not asyncio.run(security.check_password(None, "anything"))
