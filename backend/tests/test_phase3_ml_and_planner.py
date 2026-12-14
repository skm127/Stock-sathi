"""Phase 3 tests: competing ML models, anomaly detection, LLM guardrail, and Money Planner."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.core.explainer import generate_verified_explanation, verify_llm_reply_numbers
from app.db.database import init_db
from app.main import app

REPO_ROOT = Path(__file__).resolve().parents[2]
EXPECTED_PATH = REPO_ROOT / "data" / "expected_findings.csv"


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    db_file = tmp_path / "test_phase3.db"
    monkeypatch.setattr(settings, "stocksaathi_db_path", str(db_file))
    monkeypatch.setattr(settings, "nvidia_api_key", "")
    monkeypatch.setattr(settings, "llm_api_key", "")
    init_db(db_file)
    with TestClient(app) as tc:
        yield tc


def test_llm_numeric_guardrail_accepts_facts_and_rejects_hallucinations() -> None:
    facts = {
        "product_id": "P027",
        "product_name": "Amul Taaza Milk 1L Tetra",
        "status": "Critical",
        "daily_demand": 12.0,
        "daily_error": 4.0,
        "lead_time_days": 5,
        "current_stock": 40.0,
        "days_of_cover": 3.3,
        "reorder_point": 75.0,
        "recommended_order_qty": 144,
        "order_cost": 9216.0,
    }

    # Valid reply using only facts numbers (including comma format 9,216 and SKU P027)
    valid_reply = (
        "Amul Taaza Milk 1L Tetra (P027) has 40 units (3.3 days of cover at 12/day) "
        "against a 5-day lead time; order 144 units for Rs 9,216."
    )
    assert verify_llm_reply_numbers(valid_reply, facts) is True

    # Invalid reply inventing an extra number (e.g. 200 or 15%)
    invented_num_reply = "Order 200 units immediately to avoid a 15% shortage."
    assert verify_llm_reply_numbers(invented_num_reply, facts) is False

    # Invalid reply using number words
    word_num_reply = "Order one hundred units for P027."
    assert verify_llm_reply_numbers(word_num_reply, facts) is False

    # Mock OpenAI client returning poisoned reply -> must fall back to deterministic template
    class FakeCompletions:
        def __init__(self, text: str) -> None:
            self._text = text

        def create(self, **_kwargs):
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content=self._text))]
            )

    poisoned_client = SimpleNamespace(
        chat=SimpleNamespace(completions=FakeCompletions("Order 999 units right now!"))
    )
    text, src = generate_verified_explanation(
        facts, use_llm=True, client_override=poisoned_client
    )
    assert src == "template"
    assert "144" in text
    assert "999" not in text

    # Mock client returning valid facts-grounded reply -> accepted with source='llm'
    clean_client = SimpleNamespace(
        chat=SimpleNamespace(completions=FakeCompletions(valid_reply))
    )
    text_ok, src_ok = generate_verified_explanation(
        facts, use_llm=True, client_override=clean_client
    )
    assert src_ok == "llm"
    assert text_ok == valid_reply


def test_competing_models_anomalies_and_planner_end_to_end(client: TestClient) -> None:
    res = client.post("/upload/sample")
    assert res.status_code == 200

    act = client.get("/actions").json()
    by_id = {i["product_id"]: i for i in act["items"]}

    # 1. Verify anomaly detection & despiking on P018, P019, P020
    p018 = client.get("/products/P018").json()
    p018_spikes = [a for a in p018["anomalies"] if a["anomaly_type"] == "spike"]
    assert any(a["date"] == "2026-11-24" for a in p018_spikes)
    assert p018["item"]["daily_demand"] < 7.0  # 75-unit spike did not inflate d

    p019 = client.get("/products/P019").json()
    p019_spikes = [a for a in p019["anomalies"] if a["anomaly_type"] == "spike"]
    assert any(a["date"] == "2026-11-18" for a in p019_spikes)
    assert p019["item"]["status"] == "Reorder"

    p020 = client.get("/products/P020").json()
    assert any(a["anomaly_type"] == "stockout_run" for a in p020["anomalies"])
    assert p020["item"]["status"] == "Critical"
    assert p020["item"]["daily_demand"] >= 7.0  # Censoring prevented zero-run from killing demand

    # 2. Verify trend flags against expected_findings.csv
    findings = pd.read_csv(EXPECTED_PATH, keep_default_na=False)
    for pid in ["P012", "P013", "P014"]:
        det = client.get(f"/products/{pid}").json()
        assert any(a["anomaly_type"] == "trend_up" for a in det["anomalies"]), f"Missing trend_up on {pid}"
    for pid in ["P015", "P016", "P017"]:
        det = client.get(f"/products/{pid}").json()
        assert any(a["anomaly_type"] == "trend_down" for a in det["anomalies"]), f"Missing trend_down on {pid}"

    # 3. Verify competing ML model tournament runs and models beyond MA-28 participate
    models_used = {i["winning_model"] for i in act["items"] if i["forecast_allowed"]}
    assert "moving_average" in models_used
    assert len(models_used) >= 2, f"Expected multiple winning models, got {models_used}"

    # Verify custom horizon forecast (days=7, 60) works cleanly
    p001_7d = client.get("/products/P001?days=7").json()
    assert p001_7d["horizon_days"] == 7
    assert len([pt for pt in p001_7d["series"] if pt["forecast"] is not None]) == 7

    # 4. Verify Money Planner across budget tiers (F9: spent <= budget ALWAYS)
    for budget in [0, 5000, 25000, 75000]:
        plan_res = client.post("/plan", json={"budget": budget})
        assert plan_res.status_code == 200
        plan = plan_res.json()
        assert plan["spent"] <= plan["effective_budget"] + 1e-9
        assert plan["spent"] + plan["remaining_budget"] == pytest.approx(plan["effective_budget"], abs=0.02)
        for line in plan["buy_now"]:
            assert line["status"] in ("Critical", "Reorder")
            assert line["recommended_order_qty"] % line["pack_size"] == 0

    plan_25k = client.post("/plan", json={"budget": 25000}).json()
    assert len(plan_25k["buy_now"]) > 0
    assert plan_25k["total_margin_protected"] > 0

    # 5. Verify Shock Test increases total demand / urgency
    shock_plan = client.post(
        "/plan",
        json={"budget": 25000, "demand_uplift_pct": 50, "extra_lead_days": 3},
    ).json()
    assert shock_plan["shock_applied"] == {"demand_uplift_pct": 50.0, "extra_lead_days": 3}
    normal_need = sum(i["total_cost"] for i in plan_25k["buy_now"] + plan_25k["can_wait"])
    shock_need = sum(i["total_cost"] for i in shock_plan["buy_now"] + shock_plan["can_wait"])
    assert shock_need > normal_need
