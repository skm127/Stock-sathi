"""Phase 4 tests: Time Machine zero-leakage replay, Test Report F8, and Hindi/Odia templates."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.core.explainer import verify_llm_reply_numbers
from app.db.database import init_db
from app.main import app


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    db_file = tmp_path / "test_phase4.db"
    monkeypatch.setattr(settings, "stocksaathi_db_path", str(db_file))
    monkeypatch.setattr(settings, "nvidia_api_key", "")
    monkeypatch.setattr(settings, "llm_api_key", "")
    init_db(db_file)
    with TestClient(app) as tc:
        yield tc


def test_time_machine_strict_zero_future_leakage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Mutating sales AFTER cutoff_date must not alter any model predictions or other SKUs."""
    db1 = tmp_path / "db1.db"
    monkeypatch.setattr(settings, "stocksaathi_db_path", str(db1))
    init_db(db1)

    with TestClient(app) as tc:
        assert tc.post("/upload/sample").status_code == 200
        res1 = tc.post("/replay", json={"cutoff_date": "2026-11-10", "days": 30})
        assert res1.status_code == 200
        r1 = res1.json()

        assert r1["is_simulation"] is True
        assert "SIMULATION" in r1["simulation_label"]
        assert len(r1["per_product"]) > 20

        # Mutate post-cutoff demand ONLY on P001 inside SQLite
        conn = sqlite3.connect(str(db1))
        conn.execute(
            "UPDATE sales_daily SET quantity_sold = 999 WHERE product_id = 'P001' AND date > '2026-11-10'"
        )
        conn.commit()
        conn.close()

        res2 = tc.post("/replay", json={"cutoff_date": "2026-11-10", "days": 30})
        assert res2.status_code == 200
        r2 = res2.json()

        # Because models (including global pooled LightGBM) train strictly <= 2026-11-10,
        # mutating P001 after 2026-11-10 must leave EVERY other product byte-identical!
        other1 = {p["product_id"]: p for p in r1["per_product"] if p["product_id"] != "P001"}
        other2 = {p["product_id"]: p for p in r2["per_product"] if p["product_id"] != "P001"}
        assert other1 == other2

        # Invalid future cutoff date must return 400
        bad_res = tc.post("/replay", json={"cutoff_date": "2026-12-10", "days": 30})
        assert bad_res.status_code == 400


def test_test_report_coverage_wape_and_expected_findings(client: TestClient) -> None:
    assert client.post("/upload/sample").status_code == 200

    rep_res = client.get("/test-report")
    assert rep_res.status_code == 200
    rep = rep_res.json()

    assert rep["row_accounting_passed"] is True
    rec = rep["sales_value_reconciliation"]
    assert rec["raw_file_sales_value"] == pytest.approx(
        rec["loaded_sales_value"] + rec["rejected_sales_value"], abs=0.01
    )

    cov = rep["coverage"]
    assert cov["total_products"] == 51
    assert cov["products_with_status"] == 51
    assert cov["products_declined_to_guess"] == 1  # P046 (<14 days)

    acc = rep["accuracy"]
    assert acc["overall_model_wape"] is not None
    assert acc["overall_baseline_wape"] is not None
    assert acc["overall_model_wape"] <= acc["overall_baseline_wape"]

    cmp_res = rep["expected_findings_comparison"]
    assert cmp_res["available"] is True
    assert cmp_res["misses"] == [], f"Expected 0 misses against expected_findings.csv, got {cmp_res['misses']}"
    assert cmp_res["matched"] == cmp_res["total"]


def test_hindi_and_odia_explanations_preserve_exact_facts_numbers(client: TestClient) -> None:
    assert client.post("/upload/sample").status_code == 200

    for lang in ("hi", "or"):
        act = client.get(f"/actions?lang={lang}").json()
        assert len(act["items"]) == 51
        det = client.get(f"/products/P027?days=30&lang={lang}").json()
        assert det["item"]["explanation_text"]
        assert verify_llm_reply_numbers(det["item"]["explanation_text"], det["facts"]) is True
