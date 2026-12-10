"""Front Desk's Home (PAGES 9, decision 053): results to give out, samples to collect,
requests to pay. Read-only; Front Desk and the Manager only."""

from typing import Any

from fastapi.testclient import TestClient

from app.modules.delivery.tests.test_reports import (  # shared set-up
    _released,
    captured,
    lab,
    people,
)

__all__ = ["captured", "lab", "people"]  # fixtures used by name below


def _home(client: TestClient, headers: dict[str, str]) -> Any:
    return client.get("/v1/home/front-desk", headers=headers)


def test_a_released_result_is_ready_to_give_out(
    client: TestClient, people: dict[str, dict[str, str]]
) -> None:
    sample_id = _released(client, people, potassium="4.2", phone="2348030000000")

    home = _home(client, people["desk"]).json()
    ready = next(i for i in home["ready"] if i["sample_id"] == sample_id)
    assert ready["patient_name"] == "O'BRIEN, Ada"
    assert ready["tests"] == ["EUCR"]
    assert ready["has_phone"] is True
    assert ready["link_made_at"] is None
    assert ready["lab_no"]
    assert home["ready_days"] == 3

    # Once a link is made, Home says so: nobody sends it twice by mistake.
    client.post(f"/v1/reports/sample/{sample_id}/patient-link", headers=people["desk"])
    again = _home(client, people["desk"]).json()
    assert next(i for i in again["ready"] if i["sample_id"] == sample_id)["link_made_at"]


def test_unreleased_results_are_not_listed(
    client: TestClient, people: dict[str, dict[str, str]]
) -> None:
    sample_id = _released(client, people, potassium="4.2", release=False)
    ready = _home(client, people["desk"]).json()["ready"]
    assert sample_id not in [i["sample_id"] for i in ready]


def test_unpaid_requests_and_uncollected_samples_are_listed(
    client: TestClient, people: dict[str, dict[str, str]]
) -> None:
    manager, desk = people["manager"], people["desk"]
    client.post("/v1/catalogue/defaults", headers=manager)
    tests = {t["code"]: t for t in client.get("/v1/catalogue/tests", headers=manager).json()}
    fbs = tests["FBS"]["id"]
    client.patch(f"/v1/catalogue/tests/{fbs}", json={"price_kobo": 150_000}, headers=manager)
    patient = client.post(
        "/v1/patients",
        json={"surname": "Bello", "other_names": "Musa", "sex": "M", "date_of_birth": "1980-01-01"},
        headers=desk,
    ).json()["id"]
    made = client.post(
        "/v1/requests", json={"patient_id": patient, "test_ids": [fbs]}, headers=desk
    ).json()

    home = _home(client, desk).json()
    to_pay = next(i for i in home["to_pay"] if i["request_id"] == made["id"])
    assert to_pay["patient_name"] == "BELLO, Musa"
    assert to_pay["amount_kobo"] == made["amount_kobo"]
    to_collect = [i for i in home["to_collect"] if i["request_id"] == made["id"]]
    assert [i["tests"] for i in to_collect] == [["FBS"]]

    client.post(
        f"/v1/requests/{made['id']}/payment",
        json={"method": "cash", "amount_kobo": made["amount_kobo"]},
        headers=desk,
    )
    client.post(f"/v1/samples/{to_collect[0]['sample_id']}/collect", json={}, headers=desk)
    after = _home(client, desk).json()
    assert made["id"] not in [i["request_id"] for i in after["to_pay"]]
    assert made["id"] not in [i["request_id"] for i in after["to_collect"]]


def test_only_front_desk_and_the_manager_see_it(
    client: TestClient, people: dict[str, dict[str, str]]
) -> None:
    assert _home(client, people["manager"]).status_code == 200
    for who in ("chem", "chief"):
        assert _home(client, people[who]).status_code == 403
