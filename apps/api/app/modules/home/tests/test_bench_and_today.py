"""Home for the bench and the Manager (PAGES 9, decision 054)."""

from fastapi.testclient import TestClient

from app.modules.delivery.tests.test_reports import (  # shared set-up
    _released,
    captured,
    lab,
    people,
)

__all__ = ["captured", "lab", "people"]  # fixtures used by name below


def test_the_bench_sees_its_own_sections_and_only_chiefs_see_what_to_verify(
    client: TestClient, people: dict[str, dict[str, str]]
) -> None:
    _released(client, people, potassium="4.2", release=False)  # results in, not verified

    chief = client.get("/v1/home/bench", headers=people["chief"]).json()
    assert chief["sections"] == [
        {"section": "chem_path", "waiting": 0, "overdue": 0, "stat": 0, "to_verify": 1}
    ]
    scientist = client.get("/v1/home/bench", headers=people["chem"]).json()
    assert scientist["sections"][0]["to_verify"] is None  # Lab Scientists never verify
    other = client.get("/v1/home/bench", headers=people["haem_chief"]).json()
    assert other["sections"] == [
        {"section": "haematology", "waiting": 0, "overdue": 0, "stat": 0, "to_verify": 0}
    ]
    for who in ("desk", "manager"):
        assert client.get("/v1/home/bench", headers=people[who]).status_code == 403


def test_waiting_samples_count_until_results_are_in(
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
        "/v1/requests",
        json={"patient_id": patient, "test_ids": [fbs], "priority": "stat"},
        headers=desk,
    ).json()
    client.post(
        f"/v1/requests/{made['id']}/payment",
        json={"method": "cash", "amount_kobo": made["amount_kobo"]},
        headers=desk,
    )
    sample = made["containers"][0]["id"]
    client.post(f"/v1/samples/{sample}/collect", json={}, headers=desk)
    client.post(f"/v1/samples/{sample}/receive", headers=people["chem"])

    counts = client.get("/v1/home/bench", headers=people["chem"]).json()["sections"][0]
    assert (counts["waiting"], counts["stat"]) == (1, 1)


def test_the_manager_sees_today_from_the_labs_midnight(
    client: TestClient, people: dict[str, dict[str, str]]
) -> None:
    _released(client, people, potassium="4.2")

    today = client.get("/v1/home/today", headers=people["manager"]).json()
    assert today["requests"] == 1
    assert (today["received"], today["released"], today["rejected"]) == (1, 1, 0)
    assert today["paid_kobo"] == 1000  # the price set in the shared set-up
    for who in ("desk", "chief", "chem"):
        assert client.get("/v1/home/today", headers=people[who]).status_code == 403
