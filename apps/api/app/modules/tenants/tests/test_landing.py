"""A public landing page for every lab (decision 055): there from the day the lab
joins, written by the Manager, public without sign-in, and showing nothing private."""

from typing import Any
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import Connection, text

from app.modules.delivery.tests.test_reports import (  # shared set-up
    captured,
    lab,
    people,
)
from app.testing import png_size, real_png

__all__ = ["captured", "lab", "people"]  # fixtures used by name below

PNG = real_png()  # a genuine picture: uploads are decoded and rebuilt
L = "/v1/lab/landing"


def _put(client: TestClient, headers: dict[str, str], body: dict[str, Any]) -> Any:
    return client.put(L, json=body, headers={**headers, "Idempotency-Key": str(uuid4())})


def test_every_lab_has_a_page_from_the_day_it_joins(
    client: TestClient, people: dict[str, dict[str, str]]
) -> None:
    slug = client.get(L, headers=people["manager"]).json()["slug"]

    page = client.get(f"/v1/labs/{slug}/landing")

    assert page.status_code == 200, page.text
    body = page.json()
    assert body["status"] == "active"
    assert body["template"] == "classic"
    assert (body["statement"], body["about"], body["background_version"]) == (None, None, None)


def test_the_manager_writes_it_and_every_change_is_audited(
    client: TestClient, db: Connection, people: dict[str, dict[str, str]]
) -> None:
    manager = people["manager"]
    saved = _put(
        client,
        manager,
        {
            "template": "split",
            "statement": "  Results you can trust, on time.  ",
            "about": "A fictional lab used for tests.",
            "mission": "Accurate results for every patient.",
            "vision": "",
        },
    )

    assert saved.status_code == 200, saved.text
    assert saved.json()["statement"] == "Results you can trust, on time."  # trimmed
    assert saved.json()["vision"] is None  # blank clears it
    public = client.get(f"/v1/labs/{saved.json()['slug']}/landing").json()
    assert (public["template"], public["mission"]) == (
        "split",
        "Accurate results for every patient.",
    )
    before, after = db.execute(
        text("SELECT before, after FROM audit_log WHERE action = 'lab.landing_updated'")
    ).one()
    assert before["template"] == "classic" and after["template"] == "split"
    assert "vision" not in after  # unchanged (it was empty) is not recorded

    # Only the Manager.
    for who in ("desk", "chief", "chem"):
        assert _put(client, people[who], {"template": "simple"}).status_code == 403


def test_text_has_limits(client: TestClient, people: dict[str, dict[str, str]]) -> None:
    too_long = _put(client, people["manager"], {"statement": "x" * 161})
    assert too_long.status_code == 422
    assert _put(client, people["manager"], {"template": "fancy"}).status_code == 422


def test_the_picture_is_checked_and_public(
    client: TestClient, people: dict[str, dict[str, str]]
) -> None:
    manager = {**people["manager"], "Idempotency-Key": str(uuid4())}

    def upload(data: bytes) -> Any:
        return client.put(f"{L}/background", files={"background": ("x.png", data)}, headers=manager)

    svg = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
    assert upload(svg).json()["code"] == "background_type"  # judged by content, not name
    assert upload(PNG + b"\x00" * (4 * 1024 * 1024)).json()["code"] == "background_too_large"

    done = upload(PNG)
    assert done.status_code == 200, done.text
    slug, version = done.json()["slug"], done.json()["background_version"]
    assert version
    assert client.get(f"/v1/labs/{slug}/landing").json()["background_version"] == version
    picture = client.get(f"/v1/labs/{slug}/background")
    assert picture.status_code == 200
    assert png_size(picture.content) == (8, 8)  # the rebuilt picture
    assert picture.headers["x-content-type-options"] == "nosniff"

    removed = client.delete(f"{L}/background", headers=manager).json()
    assert removed["background_version"] is None
    assert client.get(f"/v1/labs/{slug}/background").status_code == 404


def test_nothing_private_is_public(
    client: TestClient, db: Connection, lab: UUID, people: dict[str, dict[str, str]]
) -> None:
    client.patch(
        "/v1/lab/settings",
        json={"signatories": [{"name": "Dr Funmi Bello", "title": "Consultant"}]},
        headers={**people["manager"], "Idempotency-Key": str(uuid4())},
    )
    slug = client.get(L, headers=people["manager"]).json()["slug"]
    public = client.get(f"/v1/labs/{slug}/landing").json()
    assert set(public) == {
        "name",
        "slug",
        "status",
        "logo_version",
        "background_version",
        "address",
        "phone",
        "email",
        "template",
        "statement",
        "about",
        "mission",
        "vision",
    }
    assert "Funmi" not in str(public)
    assert client.get("/v1/labs/no-such-lab/landing").status_code == 404
    assert client.get("/v1/labs/Bad_Slug!/landing").status_code == 404

    # A suspended lab still has a page; it says so (the web shows no sign-in).
    db.execute(text("UPDATE labs SET status = 'suspended' WHERE id = :id"), {"id": lab})
    assert client.get(f"/v1/labs/{slug}/landing").json()["status"] == "suspended"
