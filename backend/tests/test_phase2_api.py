"""Phase 2 end-to-end FastAPI integration tests."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.db.database import init_db
from app.main import app

REPO_ROOT = Path(__file__).resolve().parents[2]
BROKEN_DIR = REPO_ROOT / "data" / "fixtures" / "broken"
EXPECTED_PATH = REPO_ROOT / "data" / "expected_findings.csv"


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    db_file = tmp_path / "test_stocksaathi.db"
    monkeypatch.setattr(settings, "stocksaathi_db_path", str(db_file))
    init_db(db_file)
    with TestClient(app) as tc:
        yield tc


def test_empty_state_and_health(client: TestClient) -> None:
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}

    q = client.get("/quality")
    assert q.status_code == 200
    assert q.json()["dataset_id"] is None

    act = client.get("/actions")
    assert act.status_code == 404


def test_sample_dataset_end_to_end_and_row_accounting(client: TestClient) -> None:
    res = client.post("/upload/sample")
    assert res.status_code == 200
    q = res.json()

    assert q["has_sales"] is True
    assert q["has_inventory"] is True
    assert q["has_products"] is True
    assert "P999" in q["unknown_products"]
    assert len(q["files"]) == 3

    # Check strict row accounting across all 3 files against expected_findings.csv
    findings = pd.read_csv(EXPECTED_PATH, keep_default_na=False)
    for f in q["files"]:
        assert f["status"] == "loaded"
        assert f["rows_read"] == f["accepted_count"] + f["flagged_count"] + f["rejected_count"]

    sales_file = next(f for f in q["files"] if f["file_type"] == "sales")
    inv_file = next(f for f in q["files"] if f["file_type"] == "inventory")
    prod_file = next(f for f in q["files"] if f["file_type"] == "products")

    assert (sales_file["rows_read"], sales_file["accepted_count"], sales_file["flagged_count"], sales_file["rejected_count"]) == (26877, 26865, 9, 3)
    assert sales_file["raw_sales_value"] == pytest.approx(21130416.0, abs=0.01)
    assert sales_file["loaded_sales_value"] == pytest.approx(21130040.0, abs=0.01)
    assert sales_file["rejected_sales_value"] == pytest.approx(376.0, abs=0.01)

    assert (inv_file["rows_read"], inv_file["accepted_count"], inv_file["flagged_count"], inv_file["rejected_count"]) == (51, 47, 3, 1)
    assert (prod_file["rows_read"], prod_file["accepted_count"], prod_file["flagged_count"], prod_file["rejected_count"]) == (52, 50, 1, 1)

    # Verify Actions & KPIs
    act_res = client.get("/actions")
    assert act_res.status_code == 200
    act = act_res.json()
    assert act["stock_advice_disabled"] is False
    assert act["kpis"]["total_products"] == 51  # P001..P050 + unknown P999

    by_id = {i["product_id"]: i for i in act["items"]}
    # Key Phase 2 baseline checks
    assert by_id["P046"]["forecast_allowed"] is False
    assert by_id["P046"]["status"] == "Insufficient Data"
    assert by_id["P047"]["forecast_allowed"] is True
    assert by_id["P047"]["confidence"] == "low"
    assert by_id["P048"]["status"] == "Forecast Only"
    assert by_id["P049"]["lead_time_assumed"] is True
    assert by_id["P049"]["lead_time_days"] == 7
    assert by_id["P049"]["status"] == "Critical"
    assert by_id["P050"]["status"] == "Needs Stock Count"
    assert by_id["P021"]["status"] == "Dead"
    assert by_id["P021"]["recommended_order_qty"] == 0
    assert by_id["P024"]["status"] == "Slow"
    assert by_id["P024"]["recommended_order_qty"] == 0
    assert by_id["P027"]["status"] == "Critical"
    assert by_id["P027"]["recommended_order_qty"] > 0
    assert by_id["P999"]["is_unknown_placeholder"] is True

    # Verify Product detail & horizon forecast endpoints
    p_det = client.get("/products/P027?days=14")
    assert p_det.status_code == 200
    det_json = p_det.json()
    assert det_json["horizon_days"] == 14
    assert det_json["total_forecast"] > 0
    assert det_json["p10_total"] <= det_json["total_forecast"] <= det_json["p90_total"]

    fc_res = client.get("/forecast?days=30")
    assert fc_res.status_code == 200
    assert fc_res.json()["horizon_days"] == 30
    assert len(fc_res.json()["items"]) == 51

    # Verify ALL 50 product statuses against expected_findings.csv
    prod_findings = findings[findings["scope"] == "product"]
    mismatches = []
    for _, row in prod_findings.iterrows():
        pid = row["target_id"]
        if by_id[pid]["status"] != row["expected_status"]:
            mismatches.append((pid, row["expected_status"], by_id[pid]["status"]))
    assert mismatches == [], f"Unexpected status mismatches vs expected_findings.csv: {mismatches}"


def test_renamed_columns_inspect_and_sales_only_mode(client: TestClient) -> None:
    renamed_bytes = (BROKEN_DIR / "renamed_columns_sales.csv").read_bytes()
    inspect_res = client.post(
        "/upload/inspect",
        files={"sales": ("renamed_columns_sales.csv", renamed_bytes, "text/csv")},
    )
    assert inspect_res.status_code == 200
    info = inspect_res.json()["files"][0]
    assert info["missing_required"] == []
    assert info["suggested_mapping"]["date"] == "txn_date"

    upload_res = client.post(
        "/upload",
        files={"sales": ("renamed_columns_sales.csv", renamed_bytes, "text/csv")},
        data={"column_mappings": json.dumps({"sales": info["suggested_mapping"]})},
    )
    assert upload_res.status_code == 200
    q = upload_res.json()
    assert q["has_sales"] is True
    assert q["has_inventory"] is False

    # Sales-only mode: forecasts & patterns exist, stock advice is disabled
    act = client.get("/actions").json()
    assert act["stock_advice_disabled"] is True
    assert all(item["stock_advice_disabled"] is True for item in act["items"])
    assert all(item["recommended_order_qty"] == 0 for item in act["items"])
