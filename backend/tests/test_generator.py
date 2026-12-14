"""Phase 1 verification tests for synthetic data generator, planted cases, and answer key."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from scripts.generate_data import END_DATE, START_DATE, generate_all

REPO_ROOT = Path(__file__).resolve().parents[2]
SYNTH_DIR = REPO_ROOT / "data" / "synthetic"
BROKEN_DIR = REPO_ROOT / "data" / "fixtures" / "broken"
EXPECTED_PATH = REPO_ROOT / "data" / "expected_findings.csv"


def _load_clean_daily_sales() -> pd.DataFrame:
    """Load synthetic sales excluding the 3 corrupt/rejected and 3 duplicate rows."""
    raw = pd.read_csv(SYNTH_DIR / "sales.csv", dtype=str)
    parsed_dates = pd.to_datetime(raw["date"], format="%Y-%m-%d", errors="coerce")
    parsed_qty = pd.to_numeric(raw["quantity"], errors="coerce")
    valid = raw[parsed_dates.notna() & parsed_qty.notna()].copy()
    valid["date"] = parsed_dates[valid.index].dt.date
    valid["quantity"] = parsed_qty[valid.index].astype(float)
    valid = valid.drop_duplicates(subset=["transaction_id"], keep="first")
    return valid


def test_deterministic_regeneration(tmp_path: Path) -> None:
    """Running the generator twice with the fixed seed yields byte-identical CSVs."""
    generate_all(tmp_path)
    for rel in [
        "data/synthetic/products.csv",
        "data/synthetic/inventory.csv",
        "data/synthetic/sales.csv",
        "data/expected_findings.csv",
    ]:
        assert (tmp_path / rel).read_bytes() == (REPO_ROOT / rel).read_bytes(), f"Non-deterministic {rel}"


def test_schema_and_50_products_18_months() -> None:
    products = pd.read_csv(SYNTH_DIR / "products.csv", keep_default_na=False)
    inventory = pd.read_csv(SYNTH_DIR / "inventory.csv", keep_default_na=False)
    sales = pd.read_csv(SYNTH_DIR / "sales.csv", keep_default_na=False)

    assert list(products.columns) == [
        "product_id", "product_name", "category", "pack_size", "shelf_life_days", "launch_date"
    ]
    assert list(inventory.columns) == [
        "product_id", "current_stock", "reorder_level", "unit_cost", "lead_time_days", "on_order_qty"
    ]
    assert list(sales.columns) == [
        "date", "product_id", "quantity", "selling_price", "sales_value", "transaction_id"
    ]

    # 50 distinct catalog SKUs + 1 duplicate + 1 invalid P997 in products.csv
    assert len(products) == 52
    valid_skus = [f"P{i:03d}" for i in range(1, 51)]
    assert set(valid_skus).issubset(set(products["product_id"]))
    assert len(inventory) == 51  # 50 SKUs + 1 bad-numeric P998

    clean = _load_clean_daily_sales()
    assert clean["date"].min() == START_DATE
    assert clean["date"].max() == END_DATE
    assert (END_DATE - START_DATE).days + 1 == 549  # 18 months


def test_planted_row_faults_and_returns() -> None:
    sales = pd.read_csv(SYNTH_DIR / "sales.csv", keep_default_na=False)
    inventory = pd.read_csv(SYNTH_DIR / "inventory.csv", keep_default_na=False)
    products = pd.read_csv(SYNTH_DIR / "products.csv", keep_default_na=False)

    # Sales row faults: 3 dup txn, 3 value mismatch, 3 unknown P999, 3 unreadable, 4 returns
    assert sales["transaction_id"].duplicated(keep="first").sum() == 3
    assert (sales["product_id"] == "P999").sum() == 3

    parsed_date = pd.to_datetime(sales["date"], format="%Y-%m-%d", errors="coerce")
    parsed_qty = pd.to_numeric(sales["quantity"], errors="coerce")
    assert (~(parsed_date.notna() & parsed_qty.notna())).sum() == 3

    valid_num = sales[parsed_date.notna() & parsed_qty.notna()].copy()
    valid_num["qty_f"] = parsed_qty[valid_num.index]
    valid_num["price_f"] = pd.to_numeric(valid_num["selling_price"])
    valid_num["val_f"] = pd.to_numeric(valid_num["sales_value"])

    assert (valid_num["qty_f"] < 0).sum() == 4
    mismatches = (valid_num["val_f"] - (valid_num["qty_f"] * valid_num["price_f"])).abs() > 0.01
    assert mismatches.sum() == 3

    # Inventory faults: P048 blank stock, P049 blank lead_time, P050 stock=-3, P998 unit_cost='oops'
    inv_by_id = inventory.set_index("product_id")
    assert inv_by_id.loc["P048", "current_stock"] == ""
    assert inv_by_id.loc["P049", "lead_time_days"] == ""
    assert inv_by_id.loc["P050", "current_stock"] == "-3"
    assert inv_by_id.loc["P998", "unit_cost"] == "oops"

    # Products faults: duplicate P001 + P997 blank category
    assert (products["product_id"] == "P001").sum() == 2
    assert products.loc[products["product_id"] == "P997", "category"].iloc[0] == ""


def test_planted_demand_patterns_and_anomalies() -> None:
    clean = _load_clean_daily_sales()
    clean = clean[clean["product_id"] != "P999"]
    daily = clean.groupby(["product_id", "date"])["quantity"].sum().unstack(fill_value=0)
    full_idx = [START_DATE + timedelta(days=i) for i in range((END_DATE - START_DATE).days + 1)]
    daily = daily.reindex(columns=full_idx, fill_value=0.0)

    # 1. Weekend & festival uplift on P001-P005
    for pid in [f"P{i:03d}" for i in range(1, 6)]:
        s = daily.loc[pid]
        weekend_mean = s[[d for d in full_idx if d.weekday() in (4, 5, 6)]].mean()
        weekday_mean = s[[d for d in full_idx if d.weekday() in (0, 1, 2, 3)]].mean()
        assert weekend_mean > weekday_mean * 1.35

    # 2. Summer (P006-P008) vs Winter (P009-P011) seasonality
    may_jun = [d for d in full_idx if d.month in (5, 6)]
    nov_dec = [d for d in full_idx if d.month in (11, 12)]
    for pid in ["P006", "P007", "P008"]:
        assert daily.loc[pid, may_jun].mean() > daily.loc[pid, nov_dec].mean() * 2.5
    for pid in ["P009", "P010", "P011"]:
        assert daily.loc[pid, nov_dec].mean() > daily.loc[pid, may_jun].mean() * 2.5

    # 3. Rising (P012-P014) and Declining (P015-P017) >30% 28d shift
    last_28 = [END_DATE - timedelta(days=i) for i in range(28)]
    prev_28 = [END_DATE - timedelta(days=i) for i in range(28, 56)]
    for pid in ["P012", "P013", "P014"]:
        pct = (daily.loc[pid, last_28].sum() - daily.loc[pid, prev_28].sum()) / daily.loc[pid, prev_28].sum()
        assert pct > 0.30, f"{pid} expected > +30%, got {pct:.2%}"
    for pid in ["P015", "P016", "P017"]:
        pct = (daily.loc[pid, last_28].sum() - daily.loc[pid, prev_28].sum()) / daily.loc[pid, prev_28].sum()
        assert pct < -0.30, f"{pid} expected < -30%, got {pct:.2%}"

    # 4. Sudden bulk spike anomalies on P018 (2026-11-24) and P019 (2026-11-18)
    for pid, adate in [("P018", date(2026, 11, 24)), ("P019", date(2026, 11, 18))]:
        series = daily.loc[pid]
        same_weekday = series[[d for d in full_idx if d.weekday() == adate.weekday()]]
        med = float(np.median(same_weekday))
        mad = float(np.median(np.abs(same_weekday - med))) * 1.4826
        z = (float(series[adate]) - med) / max(mad, 0.5)
        assert z > 3.5, f"{pid} anomaly z={z:.2f} too small"

    # 5. Long zero run on fast seller P020 (last 15 days zero, prior 30 days fast)
    last_15 = [END_DATE - timedelta(days=i) for i in range(15)]
    prior_30 = [END_DATE - timedelta(days=i) for i in range(15, 45)]
    assert daily.loc["P020", last_15].sum() == 0
    assert daily.loc["P020", prior_30].mean() > 6.0

    # 6. Dead (P021-P023 >=90d zero) and Slow (P024 30-89d zero)
    last_90 = [END_DATE - timedelta(days=i) for i in range(90)]
    for pid in ["P021", "P022", "P023"]:
        assert daily.loc[pid, last_90].sum() == 0
    last_30 = [END_DATE - timedelta(days=i) for i in range(30)]
    assert daily.loc["P024", last_30].sum() == 0
    assert daily.loc["P024", last_90].sum() > 0

    # 7. Short history products: P046 (<14d) and P047 (14-59d)
    p046_dates = clean.loc[clean["product_id"] == "P046", "date"]
    p047_dates = clean.loc[clean["product_id"] == "P047", "date"]
    assert (END_DATE - p046_dates.min()).days + 1 == 10
    assert (END_DATE - p047_dates.min()).days + 1 == 30


def test_expected_findings_and_broken_fixtures_exist() -> None:
    findings = pd.read_csv(EXPECTED_PATH, keep_default_na=False)
    assert len(findings) == 54  # 50 SKUs + P999 + 3 ingestion summary rows
    assert set(findings["scope"]) == {
        "product", "unknown_product", "ingestion_sales", "ingestion_inventory", "ingestion_products"
    }

    for fname in [
        "empty_sales.csv",
        "missing_col_sales.csv",
        "mixed_dates_bad_numbers_sales.csv",
        "renamed_columns_sales.csv",
    ]:
        assert (BROKEN_DIR / fname).exists(), f"Missing broken fixture {fname}"
    assert (BROKEN_DIR / "empty_sales.csv").read_text(encoding="utf-8") == ""
