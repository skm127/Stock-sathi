"""Unit tests for Phase 2 replenishment math, status priority, and CSV validation."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import numpy as np
import pytest

from app.core.decisions import (
    compute_order_quantity,
    compute_reorder_point,
    evaluate_product_decision,
)
from app.core.forecasting import moving_average_forecast
from app.core.validation import (
    suggest_column_mapping,
    validate_inventory_csv,
    validate_products_csv,
    validate_sales_csv,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
BROKEN_DIR = REPO_ROOT / "data" / "fixtures" / "broken"


def test_prd_worked_example_formula() -> None:
    """PRD example: d=12, s=4, L=5, stock=40, pack=24 -> Critical, ROP~75, raw~127, order=144."""
    rop = compute_reorder_point(daily_demand=12.0, daily_error=4.0, lead_time_days=5)
    raw_qty, rounded_qty = compute_order_quantity(
        daily_demand=12.0,
        daily_error=4.0,
        lead_time_days=5,
        current_stock=40.0,
        on_order_qty=0,
        pack_size=24,
    )
    assert round(rop) == 75
    assert round(raw_qty) == 127
    assert rounded_qty == 144

    dec = evaluate_product_decision(
        product_id="P027",
        product_name="Amul Taaza Milk 1L",
        reference_date=date(2026, 12, 14),
        daily_demand=12.0,
        daily_error=4.0,
        forecast_allowed=True,
        confidence="high",
        insufficient_reason=None,
        days_since_last_sale=0,
        selling_price=74.0,
        pack_size=24,
        has_inventory_data=True,
        current_stock=40.0,
        reorder_level=60.0,
        unit_cost=64.0,
        lead_time_days=5,
        lead_time_assumed=False,
        on_order_qty=0,
    )
    assert dec.status == "Critical"
    assert dec.days_of_cover == pytest.approx(3.33, abs=0.01)
    assert dec.recommended_order_qty == 144


def test_order_quantity_respects_on_order_and_never_negative() -> None:
    raw_qty, rounded = compute_order_quantity(
        daily_demand=5.0,
        daily_error=1.5,
        lead_time_days=4,
        current_stock=100.0,
        on_order_qty=50,
        pack_size=12,
    )
    assert raw_qty == 0.0
    assert rounded == 0

    _, rounded_with_oo = compute_order_quantity(
        daily_demand=6.0,
        daily_error=2.0,
        lead_time_days=4,
        current_stock=30.0,
        on_order_qty=24,
        pack_size=12,
    )
    # target = 6*11 + 1.65*2*sqrt(11) = 66 + 10.945 = 76.945; -30 - 24 = 22.945 -> ceil to 24
    assert rounded_with_oo == 24


def test_status_priority_dead_and_slow_never_ordered() -> None:
    """First match wins: Dead -> Slow -> Critical -> Reorder -> Healthy; Dead/Slow order=0."""
    # Even with stock=0 and d=0.5, no sales in 95 days -> Dead, order_qty=0
    dead_dec = evaluate_product_decision(
        product_id="P021",
        product_name="Dead Vinegar",
        reference_date=date(2026, 12, 14),
        daily_demand=0.5,
        daily_error=0.2,
        forecast_allowed=True,
        confidence="high",
        insufficient_reason=None,
        days_since_last_sale=95,
        selling_price=480.0,
        pack_size=6,
        has_inventory_data=True,
        current_stock=0.0,
        reorder_level=10.0,
        unit_cost=360.0,
        lead_time_days=5,
        lead_time_assumed=False,
        on_order_qty=0,
    )
    assert dead_dec.status == "Dead"
    assert dead_dec.recommended_order_qty == 0

    # No sales in 40 days -> Slow, order_qty=0
    slow_dec = evaluate_product_decision(
        product_id="P024",
        product_name="Slow Olives",
        reference_date=date(2026, 12, 14),
        daily_demand=0.8,
        daily_error=0.3,
        forecast_allowed=True,
        confidence="high",
        insufficient_reason=None,
        days_since_last_sale=40,
        selling_price=320.0,
        pack_size=6,
        has_inventory_data=True,
        current_stock=30.0,
        reorder_level=10.0,
        unit_cost=240.0,
        lead_time_days=7,
        lead_time_assumed=False,
        on_order_qty=0,
    )
    assert slow_dec.status == "Slow"
    assert slow_dec.recommended_order_qty == 0


def test_short_history_and_incomplete_inventory_rules() -> None:
    # Under 14 days -> no forecast
    fc_10 = moving_average_forecast("P046", np.array([3.0] * 10), horizon_days=30)
    assert fc_10.forecast_allowed is False
    assert fc_10.confidence == "none"
    assert "10 days" in (fc_10.insufficient_reason or "")

    # 14 to 59 days -> moving average marked low confidence
    fc_30 = moving_average_forecast("P047", np.array([4.0] * 30), horizon_days=30)
    assert fc_30.forecast_allowed is True
    assert fc_30.winning_model == "moving_average"
    assert fc_30.confidence == "low"

    # Blank stock -> Forecast Only
    blank_stock_dec = evaluate_product_decision(
        product_id="P048",
        product_name="Chana",
        reference_date=date(2026, 12, 14),
        daily_demand=4.5,
        daily_error=1.2,
        forecast_allowed=True,
        confidence="high",
        insufficient_reason=None,
        days_since_last_sale=0,
        selling_price=165.0,
        pack_size=10,
        has_inventory_data=True,
        current_stock=None,
        reorder_level=30.0,
        unit_cost=134.0,
        lead_time_days=4,
        lead_time_assumed=False,
        on_order_qty=0,
    )
    assert blank_stock_dec.status == "Forecast Only"
    assert blank_stock_dec.stock_advice_disabled is True
    assert blank_stock_dec.recommended_order_qty == 0

    # Negative stock -> Needs Stock Count
    neg_dec = evaluate_product_decision(
        product_id="P050",
        product_name="Masala",
        reference_date=date(2026, 12, 14),
        daily_demand=6.0,
        daily_error=1.5,
        forecast_allowed=True,
        confidence="high",
        insufficient_reason=None,
        days_since_last_sale=0,
        selling_price=60.0,
        pack_size=20,
        has_inventory_data=True,
        current_stock=-3.0,
        reorder_level=35.0,
        unit_cost=46.0,
        lead_time_days=4,
        lead_time_assumed=False,
        on_order_qty=0,
    )
    assert neg_dec.status == "Needs Stock Count"
    assert neg_dec.stock_advice_disabled is True


def test_broken_csv_fixtures_and_column_mapping() -> None:
    # 1. Empty file -> blocked cleanly
    empty_res = validate_sales_csv((BROKEN_DIR / "empty_sales.csv").read_bytes(), "empty_sales.csv")
    assert empty_res.status == "blocked"
    assert empty_res.rows_read == 0

    # 2. Missing required column -> blocked and names 'quantity'
    miss_res = validate_sales_csv((BROKEN_DIR / "missing_col_sales.csv").read_bytes(), "missing_col_sales.csv")
    assert miss_res.status == "blocked"
    assert "quantity" in (miss_res.block_reason or "")

    # 3. Mixed date formats + bad numbers -> strict row accounting
    mixed_res = validate_sales_csv(
        (BROKEN_DIR / "mixed_dates_bad_numbers_sales.csv").read_bytes(),
        "mixed_dates_bad_numbers_sales.csv",
    )
    assert mixed_res.status == "loaded"
    assert mixed_res.rows_read == 5
    assert mixed_res.accepted_count == 3  # ISO, DD/MM/YYYY, DD-MMM-YYYY
    assert mixed_res.rejected_count == 2  # 'N/A' quantity & 'not-a-date'
    assert mixed_res.rows_read == (
        mixed_res.accepted_count + mixed_res.flagged_count + mixed_res.rejected_count
    )

    # 4. Renamed columns auto-matched & loaded without code changes
    renamed_bytes = (BROKEN_DIR / "renamed_columns_sales.csv").read_bytes()
    suggested = suggest_column_mapping("sales", ["txn_date", "sku_code", "units_sold", "mrp", "total_amt", "receipt_no"])
    assert suggested["date"] == "txn_date"
    assert suggested["product_id"] == "sku_code"
    assert suggested["quantity"] == "units_sold"
    renamed_res = validate_sales_csv(renamed_bytes, "renamed_columns_sales.csv")
    assert renamed_res.status == "loaded"
    assert renamed_res.accepted_count == 2


def test_inventory_and_products_validation_accounting() -> None:
    inv_csv = (
        "product_id,current_stock,reorder_level,unit_cost,lead_time_days,on_order_qty\n"
        "P001,10,20,100,5,0\n"
        "P048,,20,100,5,0\n"
        "P049,14,20,100,,0\n"
        "P050,-3,20,100,5,0\n"
        "P998,10,20,oops,5,0\n"
    ).encode("utf-8")
    inv_res = validate_inventory_csv(inv_csv, "inventory.csv")
    assert inv_res.rows_read == 5
    assert inv_res.accepted_count == 1
    assert inv_res.flagged_count == 3
    assert inv_res.rejected_count == 1

    prod_csv = (
        "product_id,product_name,category,pack_size\n"
        "P001,Rice,Staples,4\n"
        "P001,Rice,Staples,4\n"
        "P997,Broken,,4\n"
    ).encode("utf-8")
    prod_res = validate_products_csv(prod_csv, "products.csv")
    assert prod_res.rows_read == 3
    assert prod_res.accepted_count == 1
    assert prod_res.flagged_count == 1
    assert prod_res.rejected_count == 1
