"""Live updates (decision 036): single-use tickets, per-lab channels, no patient data on
the wire, and an honest "off" when Redis isn't there. Uses the test Redis database
(TEST_REDIS_URL), like the rate-limit tests.
"""

import asyncio
import json
import os
import sys
from collections.abc import Coroutine, Iterator
from typing import Any
from uuid import UUID

import pytest
import redis
from fastapi.testclient import TestClient
from sqlalchemy import Connection

from app.core import realtime
from app.core.config import get_settings
from app.core.ids import uuid7
from app.core.security import AccessClaims
from app.modules.realtime import service
from app.testing import enable_sections, make_lab, make_user, session_headers

TEST_REDIS_URL = os.environ.get("TEST_REDIS_URL", "redis://127.0.0.1:6379/15")


@pytest.fixture
def with_redis(monkeypatch: pytest.MonkeyPatch) -> Iterator[redis.Redis]:
    store = redis.Redis.from_url(TEST_REDIS_URL)
    store.flushdb()
    monkeypatch.setattr(get_settings(), "redis_url", TEST_REDIS_URL)
    realtime.reset_for_tests()
    yield store
    realtime.reset_for_tests()
    store.flushdb()
    store.close()


@pytest.fixture
def lab(db: Connection) -> UUID:
    lab_id = make_lab(db, "demo")
    enable_sections(db, lab_id, "chem_path")
    return lab_id


@pytest.fixture
def chem(db: Connection, lab: UUID) -> dict[str, str]:
    user = make_user(
        db, lab, "tunde@demo-lab.example", roles=("lab_scientist",), sections=("chem_path",)
    )
    return session_headers(db, lab, user, ("lab_scientist",), ("chem_path",))


def _run[T](coroutine: Coroutine[Any, Any, T]) -> T:
    """Run one coroutine on a fresh loop. The cached Redis client belongs to whichever
    loop made it, so it's dropped first (the test server runs its own loop)."""
    realtime.reset_for_tests()
    options: dict[str, Any] = (
        {"loop_factory": asyncio.SelectorEventLoop} if sys.platform == "win32" else {}
    )
    return asyncio.run(coroutine, **options)


def test_a_ticket_opens_the_stream_once(
    client: TestClient, chem: dict[str, str], with_redis: redis.Redis
) -> None:
    issued = client.post("/v1/realtime/ticket", headers=chem).json()
    url = issued["stream_url"]
    assert "/v1/realtime/stream?ticket=" in url
    assert issued["expires_in"] == 60
    token = url.split("ticket=", 1)[1]

    # Stored hashed: the raw ticket never appears in Redis.
    keys = [k if isinstance(k, str) else k.decode() for k in with_redis.keys("aliquot:ticket:*")]
    assert len(keys) == 1
    assert token not in keys[0]

    first = _run(realtime.redeem_ticket(token))
    assert first is not None
    assert first["sections"] == ["chem_path"]
    assert _run(realtime.redeem_ticket(token)) is None  # single use


def test_a_bad_ticket_is_refused(client: TestClient, with_redis: redis.Redis) -> None:
    response = client.get("/v1/realtime/stream", params={"ticket": "made-up"})
    assert (response.status_code, response.json()["code"]) == (401, "ticket_invalid")


def test_without_redis_live_updates_say_they_are_off(
    client: TestClient, chem: dict[str, str]
) -> None:
    response = client.post("/v1/realtime/ticket", headers=chem)
    assert (response.status_code, response.json()["code"]) == (503, "live_updates_off")


def test_the_stream_sends_ready_then_changes_for_its_own_lab_only(
    with_redis: redis.Redis,
) -> None:
    mine, other = uuid7(), uuid7()
    claims = AccessClaims(
        user_id=uuid7(),
        lab_id=mine,
        session_id=uuid7(),
        roles=("lab_scientist",),
        sections=("chem_path",),
    )

    async def scenario() -> list[str]:
        async def never() -> bool:
            return False

        stream = service.events(claims, never)
        got = [await anext(stream)]  # ready
        listening = asyncio.ensure_future(anext(stream))
        await asyncio.sleep(0.3)  # let the subscription start
        await realtime.publish(other, "chem_path", {"type": "sample.received", "x": "theirs"})
        await realtime.publish(mine, "chem_path", {"type": "sample.received", "x": "mine"})
        got.append(await asyncio.wait_for(listening, timeout=5))
        await stream.aclose()
        return got

    ready, change = _run(scenario())

    assert ready.startswith("event: ready\n")
    assert change.startswith("event: change\n")
    assert json.loads(change.split("data: ", 1)[1]) == {"type": "sample.received", "x": "mine"}


def test_receiving_a_sample_announces_ids_only(
    client: TestClient,
    db: Connection,
    lab: UUID,
    chem: dict[str, str],
    with_redis: redis.Redis,
) -> None:
    manager = session_headers(
        db, lab, make_user(db, lab, "ifeoma@demo-lab.example", roles=("manager",)), ("manager",)
    )
    desk = session_headers(
        db,
        lab,
        make_user(db, lab, "blessing@demo-lab.example", roles=("front_desk",)),
        ("front_desk",),
    )
    client.post("/v1/catalogue/defaults", headers=manager)
    ids = {t["code"]: t["id"] for t in client.get("/v1/catalogue/tests", headers=manager).json()}
    client.patch(f"/v1/catalogue/tests/{ids['FBS']}", json={"price_kobo": 1000}, headers=manager)
    body = {"surname": "Eze", "other_names": "Ada", "sex": "F", "date_of_birth": "1990-04-12"}
    patient = client.post("/v1/patients", json=body, headers=desk).json()["id"]
    made = client.post(
        "/v1/requests", json={"patient_id": patient, "test_ids": [ids["FBS"]]}, headers=desk
    ).json()
    client.post(
        f"/v1/requests/{made['id']}/payment",
        json={"method": "cash", "amount_kobo": made["amount_kobo"]},
        headers=desk,
    )
    sample_id = made["containers"][0]["id"]
    client.post(f"/v1/samples/{sample_id}/collect", json={}, headers=desk)

    listener = with_redis.pubsub(ignore_subscribe_messages=True)
    listener.subscribe(realtime.channel(lab, "chem_path"))
    client.post(f"/v1/samples/{sample_id}/receive", headers=chem)
    message = None
    for _ in range(20):
        message = listener.get_message(timeout=0.25)
        if message:
            break
    listener.close()

    assert message is not None
    event = json.loads(message["data"])
    assert event == {"type": "sample.received", "section": "chem_path", "sample_id": sample_id}
    assert "Eze" not in message["data"].decode()  # no patient data on the wire


def test_a_dead_redis_never_fails_the_change(
    client: TestClient,
    db: Connection,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(get_settings(), "redis_url", "redis://127.0.0.1:1/0")  # nothing there
    realtime.reset_for_tests()
    _run(realtime.publish(uuid7(), "chem_path", {"type": "x"}))  # returns quietly
    realtime.reset_for_tests()
