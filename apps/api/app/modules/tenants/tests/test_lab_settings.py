"""The Manager's lab settings (PAGES 32, decision 046): contact details, logo,
signatories and timings, on their own lab only, every change audited. The lab's name,
address and timezone stay with the platform console."""

from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, text
from sqlalchemy.exc import ProgrammingError

from app.modules.delivery.tests.test_reports import (  # shared set-up
    _released,
    _work,
    captured,
    lab,
    people,
)
from app.testing import png_size, real_png

__all__ = ["captured", "lab", "people"]  # fixtures used by name below

PNG = real_png()  # a genuine picture: uploads are decoded and rebuilt
S = "/v1/lab/settings"


def _patch(client: TestClient, headers: dict[str, str], body: dict[str, Any]) -> Any:
    return client.patch(S, json=body, headers={**headers, "Idempotency-Key": str(uuid4())})


def test_defaults_then_changes_are_saved_and_audited(
    client: TestClient, db: Connection, people: dict[str, dict[str, str]]
) -> None:
    manager = people["manager"]
    first = client.get(S, headers=manager).json()
    assert (first["link_expiry_hours"], first["escalation_minutes"]) == (48, 15)
    assert (first["has_logo"], first["signatories"]) == (False, [])

    changed = _patch(
        client,
        manager,
        {
            "address": "12 Example Crescent, Ikeja",
            "phone": "+234 800 000 0000",
            "signatories": [{"name": "Dr Funmi Bello", "title": "Consultant Chemical Pathologist"}],
            "link_expiry_hours": 24,
            "escalation_minutes": 10,
            "name": "Renamed Lab",  # not editable here: ignored
        },
    )

    assert changed.status_code == 200, changed.text
    body = changed.json()
    assert body["address"] == "12 Example Crescent, Ikeja"
    assert body["signatories"][0]["name"] == "Dr Funmi Bello"
    assert (body["link_expiry_hours"], body["escalation_minutes"]) == (24, 10)
    assert body["name"] == first["name"]
    entry = db.execute(
        text("SELECT before, after FROM audit_log WHERE action = 'lab.settings_updated'")
    ).one()
    assert entry.after["escalation_minutes"] == 10 and entry.before["escalation_minutes"] is None

    cleared = _patch(client, manager, {"phone": ""}).json()
    assert cleared["phone"] is None


def test_only_the_manager_and_only_sane_values(
    client: TestClient, people: dict[str, dict[str, str]]
) -> None:
    for who in ("chief", "chem", "desk"):
        assert client.get(S, headers=people[who]).status_code == 403
        assert _patch(client, people[who], {"phone": "1"}).status_code == 403
    manager = people["manager"]
    assert _patch(client, manager, {"link_expiry_hours": 500}).status_code == 422
    assert _patch(client, manager, {"escalation_minutes": 1}).status_code == 422
    four = [{"name": f"Person {n}", "title": "Pathologist"} for n in range(4)]
    assert _patch(client, manager, {"signatories": four}).status_code == 422


def test_logo_upload_checks_the_file_and_is_public_branding(
    client: TestClient, people: dict[str, dict[str, str]]
) -> None:
    manager = {**people["manager"], "Idempotency-Key": str(uuid4())}

    def upload(data: bytes, name: str = "logo.png") -> Any:
        return client.put("/v1/lab/logo", files={"logo": (name, data)}, headers=manager)

    svg = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
    assert upload(svg, "logo.png").json()["code"] == "logo_type"  # judged by content
    assert upload(PNG + b"\x00" * (1024 * 1024 + 1)).json()["code"] == "logo_too_large"

    done = upload(PNG)
    assert done.status_code == 200, done.text
    assert done.json()["has_logo"] is True
    slug = done.json()["slug"]
    branding = client.get(f"/v1/labs/{slug}/branding").json()
    assert branding["logo_version"] == done.json()["logo_version"]
    public = client.get(f"/v1/labs/{slug}/logo")
    assert (public.status_code, public.headers["content-type"]) == (200, "image/png")
    assert png_size(public.content) == (8, 8)  # the rebuilt picture

    removed = client.delete("/v1/lab/logo", headers=manager).json()
    assert removed["has_logo"] is False
    assert client.get(f"/v1/labs/{slug}/logo").status_code == 404


def test_reports_carry_the_signatories(
    client: TestClient, lab: UUID, people: dict[str, dict[str, str]], captured: list[str]
) -> None:
    _patch(
        client,
        people["manager"],
        {"signatories": [{"name": "Dr Funmi Bello", "title": "Consultant Chemical Pathologist"}]},
    )
    _released(client, people, potassium="4.2")
    _work(lab)
    assert "Dr Funmi Bello" in captured[0]
    assert "Consultant Chemical Pathologist" in captured[0]


@pytest.mark.parametrize("column", ["name", "slug", "status", "timezone"])
def test_the_app_cannot_change_platform_owned_columns(
    app_db: Connection, lab: UUID, column: str
) -> None:
    app_db.execute(text("SELECT set_config('app.current_lab_id', :lab, false)"), {"lab": str(lab)})
    with pytest.raises(ProgrammingError, match="permission denied"):
        app_db.execute(text(f"UPDATE labs SET {column} = {column}"))  # noqa: S608 - fixed names


def test_a_storage_failure_gives_a_plain_message(
    client: TestClient, people: dict[str, dict[str, str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Storage unreachable: a message the Manager can act on, not "something went wrong"."""
    from app.core import storage

    async def unreachable(key: str, data: bytes, content_type: str) -> None:
        raise storage.StorageError("File storage not reachable")

    monkeypatch.setattr(storage, "put", unreachable)
    manager = {**people["manager"], "Idempotency-Key": str(uuid4())}
    response = client.put("/v1/lab/logo", files={"logo": ("logo.png", PNG)}, headers=manager)
    assert response.status_code == 503
    assert response.json()["code"] == "upload_unavailable"
    assert "couldn't be saved right now" in response.json()["message"]
