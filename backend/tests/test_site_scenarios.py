"""O site mostra respostas gravadas. Cada caso é refeito aqui no backend."""

import json
from pathlib import Path

import pytest

from app.database.seed import seed_demo_data

SCENARIOS = json.loads(
    (Path(__file__).resolve().parents[2] / "site" / "scenarios.json").read_text(encoding="utf-8")
)


@pytest.mark.parametrize("scenario", SCENARIOS, ids=lambda item: item["id"])
def test_site_scenario_matches_the_backend(scenario, client, db_session, auth_headers) -> None:
    seed_demo_data(db_session)
    headers = auth_headers("medico@prescripta.local", "Medico@12345")
    request = dict(scenario["request"])
    name = request.pop("medication")
    medications = client.get("/api/medications", headers=headers).json()
    request["medication_id"] = next(
        item["id"] for item in medications if item["active_ingredient"] == name
    )

    response = client.post("/api/prescriptions/check", json=request, headers=headers)

    assert response.status_code == 200, response.text
    decision, expected = response.json()["decision"], scenario["expect"]
    assert decision["decision_status"] == expected["decision_status"]
    assert set(expected["findings"]) <= {item["code"] for item in decision["findings"]}
    descriptions = " ".join(item["description"] for item in decision["findings"])
    assert all(text in descriptions for text in expected.get("descriptions", []))
    reasons = " ".join(decision["coverage"]["reasons"])
    assert all(text in reasons for text in expected["reasons"])
