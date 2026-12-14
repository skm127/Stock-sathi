"""Seeded synthetic dataset generator for StockSaathi (Phase 1).

Generates:
  - data/synthetic/products.csv
  - data/synthetic/inventory.csv
  - data/synthetic/sales.csv
  - data/expected_findings.csv   (answer key for tests; NEVER read by the app)
  - data/fixtures/broken/*.csv   (edge-case broken & renamed-column CSV fixtures)

Usage:
  python backend/scripts/generate_data.py
"""

from __future__ import annotations

import csv
import math
import sys
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

# Allow importing app.core.festivals regardless of current working directory
BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.festivals import festival_name_for_date

SEED = 42
START_DATE = date(2025, 6, 14)
END_DATE = date(2026, 12, 14)  # 549 days = 18 months ending Dec 14, 2026

SYNTHETIC_DIR = REPO_ROOT / "data" / "synthetic"
BROKEN_DIR = REPO_ROOT / "data" / "fixtures" / "broken"
EXPECTED_PATH = REPO_ROOT / "data" / "expected_findings.csv"


@dataclass(frozen=True)
class SkuSpec:
    product_id: str
    product_name: str
    category: str
    selling_price: float
    unit_cost: float
    pack_size: int
    shelf_life_days: int
    lead_time_days: Optional[int]  # None tests blank lead time
    current_stock: Optional[float]  # None tests blank stock
    reorder_level: float
    on_order_qty: int
    launch_date: date
    pattern: str
    base_daily: float
    expected_status: str
    expected_confidence: str
    expected_forecast_allowed: bool
    expected_trend: str = "stable"
    expected_seasonality: str = "none"
    expected_anomaly_date: str = ""
    expected_stockout_flag: bool = False
    expected_incomplete_flag: str = ""
    notes: str = ""


def build_sku_catalog() -> List[SkuSpec]:
    """Define the 50 Indian grocery products and their planted scenarios."""
    default_launch = date(2025, 1, 10)
    return [
        # --- P001-P005: Weekend peaks & festival spikes ---
        SkuSpec(
            "P001", "India Gate Basmati Rice 5kg", "Staples", 540.0, 450.0, 4, 365, 5, 16, 40, 0,
            default_launch, "weekend_festival", 5.2,
            "Critical", "high", True, expected_seasonality="weekend_festival",
            notes="Weekend & festival spikes; low stock triggers Critical",
        ),
        SkuSpec(
            "P002", "Fortune Sunflower Oil 1L", "Cooking Oil", 148.0, 126.0, 12, 270, 4, 260, 75, 0,
            default_launch, "weekend_festival", 8.5,
            "Healthy", "high", True, expected_seasonality="weekend_festival",
            notes="Weekend & festival spikes; well-stocked",
        ),
        SkuSpec(
            "P003", "Tata Sampann Besan 1kg", "Flours & Pulses", 115.0, 92.0, 10, 180, 4, 34, 48, 0,
            default_launch, "weekend_festival", 5.5,
            "Reorder", "high", True, expected_seasonality="weekend_festival",
            notes="Weekend & festival spikes; at reorder point",
        ),
        SkuSpec(
            "P004", "Haldiram Aloo Bhujia 400g", "Snacks", 95.0, 72.0, 12, 150, 3, 210, 45, 0,
            default_launch, "weekend_festival", 6.5,
            "Healthy", "high", True, expected_seasonality="weekend_festival",
            notes="Weekend & festival spikes; healthy cover",
        ),
        SkuSpec(
            "P005", "Amul Pure Ghee 1L", "Dairy & Staples", 620.0, 540.0, 6, 270, 5, 29, 44, 0,
            default_launch, "weekend_festival", 4.0,
            "Reorder", "high", True, expected_seasonality="weekend_festival",
            notes="Weekend & festival spikes; reorder needed",
        ),
        # --- P006-P008: Summer products (low in Nov-Dec) ---
        SkuSpec(
            "P006", "Maaza Mango Drink 1.2L", "Beverages", 75.0, 58.0, 12, 180, 4, 72, 25, 0,
            default_launch, "summer", 7.0,
            "Healthy", "high", True, expected_seasonality="summer",
            notes="Peaks May-Jun, low in Dec winter",
        ),
        SkuSpec(
            "P007", "Glucon-D Tangy Orange 500g", "Beverages", 185.0, 142.0, 12, 365, 5, 44, 18, 0,
            default_launch, "summer", 4.2,
            "Healthy", "high", True, expected_seasonality="summer",
            notes="Summer peak, low winter baseline",
        ),
        SkuSpec(
            "P008", "Amul Masti Buttermilk 200ml", "Dairy", 20.0, 15.0, 24, 90, 2, 60, 20, 0,
            default_launch, "summer", 9.0,
            "Healthy", "high", True, expected_seasonality="summer",
            notes="Summer chilled drink, winter trough",
        ),
        # --- P009-P011: Winter products (high in Nov-Dec) ---
        SkuSpec(
            "P009", "Dabur Chyawanprash 500g", "Health & Wellness", 240.0, 188.0, 6, 540, 6, 18, 50, 0,
            default_launch, "winter", 3.5,
            "Critical", "high", True, expected_seasonality="winter",
            notes="Winter surge (~8-9/day in Dec); critical stock",
        ),
        SkuSpec(
            "P010", "Dabur Pure Honey 500g", "Health & Wellness", 220.0, 172.0, 6, 540, 5, 44, 60, 0,
            default_launch, "winter", 3.0,
            "Reorder", "high", True, expected_seasonality="winter",
            notes="Winter surge (~7/day in Dec); reorder needed",
        ),
        SkuSpec(
            "P011", "Saffola Masala Oats 500g", "Breakfast", 195.0, 152.0, 10, 270, 4, 220, 45, 0,
            default_launch, "winter", 3.4,
            "Healthy", "high", True, expected_seasonality="winter",
            notes="Winter rise, well stocked",
        ),
        # --- P012-P014: Rising trend products (> +30% last 28d vs prev 28d) ---
        SkuSpec(
            "P012", "Kachi Ghani Mustard Oil 1L", "Cooking Oil", 175.0, 146.0, 12, 270, 5, 58, 72, 0,
            default_launch, "rising", 4.5,
            "Reorder", "high", True, expected_trend="trend_up",
            notes="Sustained rising demand (> +30% in last 28d)",
        ),
        SkuSpec(
            "P013", "Roasted Makhana Jar 100g", "Healthy Snacks", 140.0, 98.0, 12, 180, 5, 16, 40, 0,
            default_launch, "rising", 3.8,
            "Critical", "high", True, expected_trend="trend_up",
            notes="Rising demand; critical shortage",
        ),
        SkuSpec(
            "P014", "Organic Millet Noodles 250g", "Noodles & Pasta", 85.0, 62.0, 12, 270, 4, 200, 40, 0,
            default_launch, "rising", 3.5,
            "Healthy", "high", True, expected_trend="trend_up",
            notes="Rising demand; healthy buffer",
        ),
        # --- P015-P017: Declining trend products (< -30% last 28d vs prev 28d) ---
        SkuSpec(
            "P015", "Classic Glucose Biscuits 250g", "Snacks", 30.0, 23.0, 24, 180, 3, 120, 25, 0,
            default_launch, "declining", 9.0,
            "Healthy", "high", True, expected_trend="trend_down",
            notes="Declining demand (< -30% in last 28d)",
        ),
        SkuSpec(
            "P016", "Synthetic Orange Squash 750ml", "Beverages", 145.0, 105.0, 6, 365, 5, 220, 20, 0,
            default_launch, "declining", 4.2,
            "Slow", "high", True, expected_trend="trend_down",
            notes="Declining demand leaves >90d cover -> Slow",
        ),
        SkuSpec(
            "P017", "Refined Maida 500g", "Flours & Pulses", 32.0, 25.0, 20, 120, 4, 96, 22, 0,
            default_launch, "declining", 8.0,
            "Healthy", "high", True, expected_trend="trend_down",
            notes="Declining demand; healthy current cover",
        ),
        # --- P018-P019: Sudden single-day bulk sale anomaly ---
        SkuSpec(
            "P018", "Tata Sampann Toor Dal 1kg", "Flours & Pulses", 175.0, 148.0, 10, 270, 4, 150, 32, 0,
            default_launch, "bulk_spike_p018", 5.0,
            "Healthy", "high", True, expected_anomaly_date="2026-11-24",
            notes="Single 75-unit bulk catering spike on 2026-11-24; must not inflate d",
        ),
        SkuSpec(
            "P019", "Aashirvaad Whole Wheat Atta 10kg", "Flours & Pulses", 430.0, 372.0, 4, 180, 4, 24, 30, 0,
            default_launch, "bulk_spike_p019", 4.0,
            "Reorder", "high", True, expected_anomaly_date="2026-11-18",
            notes="Single 58-unit bulk spike on 2026-11-18; reorder based on ~4/day",
        ),
        # --- P020: Long zero run on a fast seller (stockout, NOT low demand) ---
        SkuSpec(
            "P020", "Tata Tea Gold 250g", "Beverages", 155.0, 128.0, 12, 365, 4, 0, 50, 0,
            default_launch, "stockout_zero_run", 9.0,
            "Critical", "high", True, expected_stockout_flag=True,
            notes="Fast seller (~9/day) with 15-day zero run (2026-11-30..12-14) & 0 stock -> possible stockout",
        ),
        # --- P021-P023: Dead stock (no sales in >= 90 days) ---
        SkuSpec(
            "P021", "Imported Balsamic Vinegar 500ml", "Condiments", 480.0, 360.0, 6, 720, 10, 48, 12, 0,
            default_launch, "dead_135d", 0.8,
            "Dead", "high", True,
            notes="No sales in 135 days; high cash tied up",
        ),
        SkuSpec(
            "P022", "Festive Dry Fruit Box 500g", "Gifting", 650.0, 490.0, 4, 180, 7, 36, 10, 0,
            default_launch, "dead_115d", 1.0,
            "Dead", "high", True,
            notes="No sales in 115 days; dead stock",
        ),
        SkuSpec(
            "P023", "Organic Quinoa Pack 500g", "Health Foods", 290.0, 210.0, 6, 365, 8, 54, 10, 0,
            default_launch, "dead_102d", 0.7,
            "Dead", "high", True,
            notes="No sales in 102 days; dead stock",
        ),
        # --- P024-P026: Slow stock (no sales 30-89d OR cover > 90d) ---
        SkuSpec(
            "P024", "Gourmet Green Olive Jar 450g", "Condiments", 320.0, 240.0, 6, 540, 7, 30, 10, 0,
            default_launch, "slow_48d", 0.9,
            "Slow", "high", True,
            notes="No sales in 48 days -> Slow (30-day rule)",
        ),
        SkuSpec(
            "P025", "Steel Scrubber Value 6-Pack", "Home Care", 90.0, 58.0, 12, 999, 5, 180, 12, 0,
            default_launch, "intermittent_slow", 0.35,
            "Slow", "high", True,
            notes="Sells intermittently (~0.35/day) with 180 units (>90d cover) -> Slow",
        ),
        SkuSpec(
            "P026", "Herbal Hair Oil 300ml", "Personal Care", 210.0, 150.0, 6, 540, 6, 140, 12, 0,
            default_launch, "intermittent_slow", 0.45,
            "Slow", "high", True,
            notes="Cover > 90 days -> Slow",
        ),
        # --- P027-P033: Critical & Reorder showcase SKUs ---
        SkuSpec(
            "P027", "Amul Taaza Milk 1L Tetra", "Dairy", 74.0, 64.0, 24, 180, 5, 40, 60, 0,
            default_launch, "steady", 12.0,
            "Critical", "high", True,
            notes="Matches PRD worked-example scale (d~12, L=5, stock=40, pack=24)",
        ),
        SkuSpec(
            "P028", "Maggi 2-Min Noodles 12-Pack", "Snacks", 168.0, 140.0, 12, 270, 4, 18, 55, 0,
            default_launch, "steady", 10.0,
            "Critical", "high", True,
            notes="Fast mover in Critical stockout risk",
        ),
        SkuSpec(
            "P029", "Surf Excel Quick Wash 1kg", "Home Care", 215.0, 180.0, 8, 540, 5, 14, 38, 0,
            default_launch, "steady", 6.0,
            "Critical", "high", True,
            notes="Critical laundry staple",
        ),
        SkuSpec(
            "P030", "Tata Salt Iodized 1kg", "Staples", 28.0, 22.0, 25, 720, 4, 86, 105, 0,
            default_launch, "steady", 16.0,
            "Reorder", "high", True,
            notes="Cover ~5.2d >= L=4, stock below reorder point",
        ),
        SkuSpec(
            "P031", "Parle-G Family Pack 800g", "Snacks", 90.0, 74.0, 12, 180, 4, 46, 56, 0,
            default_launch, "steady", 9.0,
            "Reorder", "high", True,
            notes="Cover ~5.1d >= L=4, below reorder threshold",
        ),
        SkuSpec(
            "P032", "Dettol Antiseptic Soap 4-Pack", "Personal Care", 152.0, 120.0, 12, 720, 5, 34, 42, 0,
            default_launch, "steady", 5.0,
            "Reorder", "high", True,
            notes="Reorder status",
        ),
        SkuSpec(
            "P033", "Colgate Strong Teeth 200g", "Personal Care", 118.0, 94.0, 12, 720, 4, 34, 45, 12,
            default_launch, "steady", 6.0,
            "Reorder", "high", True,
            notes="Exercises on_order_qty=12 deduction in order formula",
        ),
        # --- P034-P036: Intermittent / Croston SKUs ---
        SkuSpec(
            "P034", "Prestige Cooker Gasket", "Kitchen", 110.0, 72.0, 5, 999, 7, 34, 8, 0,
            default_launch, "intermittent_croston", 0.55,
            "Healthy", "medium", True,
            notes="Intermittent spare part; Croston candidate, healthy cover (~50d)",
        ),
        SkuSpec(
            "P035", "Good Knight Refill Twin Pack", "Home Care", 165.0, 125.0, 6, 720, 5, 10, 14, 0,
            default_launch, "intermittent_croston", 1.1,
            "Reorder", "medium", True,
            notes="Intermittent household item; cover ~9d >= 5, below reorder level 14",
        ),
        SkuSpec(
            "P036", "Baking Soda & Yeast Combo", "Baking", 85.0, 60.0, 10, 365, 6, 28, 8, 0,
            default_launch, "intermittent_croston", 0.6,
            "Healthy", "medium", True,
            notes="Intermittent baking SKU; healthy cover (~46d)",
        ),
        # --- P037-P045: Healthy steady staples (some carry planted row faults) ---
        SkuSpec(
            "P037", "Madhur Pure Sugar 1kg", "Staples", 52.0, 43.0, 20, 720, 4, 290, 60, 0,
            default_launch, "steady", 10.0,
            "Healthy", "high", True, notes="Healthy staple; includes return & rejected-date test row",
        ),
        SkuSpec(
            "P038", "Fortune Indori Poha 1kg", "Breakfast", 68.0, 52.0, 15, 270, 4, 180, 40, 0,
            default_launch, "steady", 6.0,
            "Healthy", "high", True, notes="Healthy; includes return & bad-qty test row",
        ),
        SkuSpec(
            "P039", "Lifebuoy Total Soap 4-Pack", "Personal Care", 136.0, 108.0, 12, 720, 4, 210, 42, 0,
            default_launch, "steady", 6.5,
            "Healthy", "high", True, notes="Healthy; includes return & blank-date test row",
        ),
        SkuSpec(
            "P040", "Vim Dishwash Gel 500ml", "Home Care", 112.0, 86.0, 12, 540, 4, 165, 35, 0,
            default_launch, "steady", 5.2,
            "Healthy", "high", True, notes="Healthy; includes return test row",
        ),
        SkuSpec(
            "P041", "Everest Kashmiri Mirch 200g", "Spices", 170.0, 132.0, 10, 365, 5, 130, 28, 0,
            default_launch, "steady", 4.0,
            "Healthy", "high", True, notes="Healthy; carries one sales_value mismatch row",
        ),
        SkuSpec(
            "P042", "Everest Haldi Powder 200g", "Spices", 78.0, 58.0, 10, 365, 5, 145, 30, 0,
            default_launch, "steady", 4.4,
            "Healthy", "high", True, notes="Healthy; carries one sales_value mismatch row",
        ),
        SkuSpec(
            "P043", "Nescafe Classic Jar 100g", "Beverages", 360.0, 292.0, 6, 540, 5, 110, 25, 0,
            default_launch, "steady", 3.5,
            "Healthy", "high", True, notes="Healthy; carries one sales_value mismatch row",
        ),
        SkuSpec(
            "P044", "Britannia Marie Gold 250g", "Snacks", 40.0, 31.0, 24, 180, 3, 280, 50, 0,
            default_launch, "steady", 9.0,
            "Healthy", "high", True, notes="Healthy steady biscuit",
        ),
        SkuSpec(
            "P045", "Kissan Fresh Tomato Ketchup 950g", "Condiments", 145.0, 112.0, 12, 365, 4, 140, 30, 0,
            default_launch, "steady", 4.2,
            "Healthy", "high", True, notes="Healthy steady condiment",
        ),
        # --- P046-P050: Short history & incomplete inventory edge cases ---
        SkuSpec(
            "P046", "Organic A2 Cow Ghee 500ml", "Dairy & Staples", 780.0, 650.0, 4, 270, 5, 24, 12, 0,
            date(2026, 12, 5), "short_10d", 3.0,
            "Insufficient Data", "none", False,
            expected_incomplete_flag="under_14_days",
            notes="10 days of history (<14d) -> NO forecast (not enough data per Prompt Rule 3)",
        ),
        SkuSpec(
            "P047", "Sprouted Millet Cookies 200g", "Snacks", 110.0, 84.0, 12, 180, 4, 140, 25, 0,
            date(2026, 11, 15), "short_30d", 4.2,
            "Healthy", "low", True,
            expected_incomplete_flag="14_to_59_days_low_confidence",
            notes="30 days of history (14-59d) -> moving average marked low confidence",
        ),
        SkuSpec(
            "P048", "Tata Sampann Kabuli Chana 1kg", "Flours & Pulses", 165.0, 134.0, 10, 365, 4, None, 30, 0,
            default_launch, "steady", 4.5,
            "Forecast Only", "high", True,
            expected_incomplete_flag="blank_stock",
            notes="Blank current_stock -> forecast runs, no shortage claim",
        ),
        SkuSpec(
            "P049", "Catch Black Pepper Powder 100g", "Spices", 120.0, 90.0, 10, 365, None, 14, 28, 0,
            default_launch, "steady", 3.5,
            "Critical", "high", True,
            expected_incomplete_flag="blank_lead_time_assumed_7",
            notes="Blank lead_time_days -> assumes 7 days; cover ~4d < 7 -> Critical",
        ),
        SkuSpec(
            "P050", "Maggi Masala-ae-Magic 12-Sachet", "Spices", 60.0, 46.0, 20, 270, 4, -3, 35, 0,
            default_launch, "steady", 6.0,
            "Needs Stock Count", "high", True,
            expected_incomplete_flag="negative_stock",
            notes="Negative current_stock=-3 -> flagged for physical stock count",
        ),
    ]


def _daily_expected_rate(spec: SkuSpec, cur_date: date, day_idx: int, total_days: int) -> float:
    """Compute deterministic daily demand intensity lambda for a SKU on cur_date."""
    if cur_date < spec.launch_date:
        return 0.0

    days_from_end = (END_DATE - cur_date).days
    lam = spec.base_daily

    # Dead & slow cutoff patterns
    if spec.pattern == "dead_135d" and days_from_end < 135:
        return 0.0
    if spec.pattern == "dead_115d" and days_from_end < 115:
        return 0.0
    if spec.pattern == "dead_102d" and days_from_end < 102:
        return 0.0
    if spec.pattern == "slow_48d" and days_from_end < 48:
        return 0.0
    if spec.pattern == "stockout_zero_run" and days_from_end < 15:
        return 0.0  # 15-day zero run (2026-11-30..2026-12-14)

    # Seasonal patterns
    day_of_year = cur_date.timetuple().tm_yday
    if spec.pattern == "summer":
        # Peak around May 28 (day ~148), flat winter floor Nov-Jan
        seasonal = 1.45 + 1.15 * math.cos(2.0 * math.pi * (day_of_year - 148) / 365.0)
        lam *= max(0.38, seasonal)
    elif spec.pattern == "winter":
        # Peak around Dec 15 (day ~349), flat summer floor May-Jul
        seasonal = 1.45 + 1.15 * math.cos(2.0 * math.pi * (day_of_year - 349) / 365.0)
        lam *= max(0.35, seasonal)

    # Trend patterns (strictly clean separation between prev_28 and last_28)
    if spec.pattern == "rising":
        # Steady until 60 days ago, then ramps cleanly up to 3.0x at END_DATE
        if days_from_end < 60:
            progress = (60 - days_from_end) / 60.0
            lam *= 1.0 + 2.0 * progress
    elif spec.pattern == "declining":
        # Steady until 60 days ago, then drops cleanly down to 0.20x at END_DATE
        if days_from_end < 60:
            progress = (60 - days_from_end) / 60.0
            lam *= max(0.20, 1.0 - 0.80 * progress)

    # Weekend & festival uplift
    is_weekend = cur_date.weekday() in (4, 5, 6)  # Fri, Sat, Sun
    fest = festival_name_for_date(cur_date)
    if spec.pattern == "weekend_festival":
        if is_weekend:
            lam *= 1.55
        if fest is not None:
            lam *= 2.05
    elif spec.pattern == "steady":
        if cur_date.weekday() in (5, 6):
            lam *= 1.15

    return max(0.0, lam)


def _sample_daily_qty(spec: SkuSpec, cur_date: date, lam: float, rng: np.random.Generator) -> int:
    """Sample daily unit quantity with planted anomalies and intermittent zeros."""
    # Exact planted single-day bulk spikes
    if spec.pattern == "bulk_spike_p018" and cur_date == date(2026, 11, 24):
        return 75
    if spec.pattern == "bulk_spike_p019" and cur_date == date(2026, 11, 18):
        return 58

    # Ensure first day of short-history SKUs always has a sale so first_sale_date == launch_date
    if spec.pattern in ("short_10d", "short_30d") and cur_date == spec.launch_date:
        return max(2, int(round(lam)))

    if lam <= 0.0:
        return 0

    if spec.pattern in ("intermittent_croston", "intermittent_slow"):
        # Buy occurs on ~16-22% of days in lumpier packs
        p_sale = min(0.32, max(0.10, lam / 3.2))
        if rng.random() > p_sale:
            return 0
        expected_size = max(1.5, lam / p_sale)
        return int(max(1, rng.poisson(expected_size)))

    # Keep non-anomaly daily noise realistic without accidental >3.5 MAD outliers
    if spec.base_daily >= 3.0 and spec.pattern in ("steady", "bulk_spike_p018", "bulk_spike_p019", "summer", "winter"):
        # Normal-like variation bounded within +/-42% on non-festival days
        sigma = max(0.8, 0.22 * lam)
        raw = float(rng.normal(lam, sigma))
        capped = min(lam * 1.42, max(0.0, raw))
        return int(round(capped))

    qty = int(rng.poisson(lam))
    if spec.pattern in ("bulk_spike_p018", "bulk_spike_p019"):
        qty = min(qty, int(round(lam * 1.8)) + 2)
    return max(0, qty)


def generate_all(output_root: Optional[Path] = None) -> Dict[str, Any]:
    """Generate synthetic CSVs, broken fixtures, and expected_findings.csv deterministically."""
    rng = np.random.default_rng(SEED)
    catalog = build_sku_catalog()
    assert len(catalog) == 50, f"Expected 50 SKUs, got {len(catalog)}"

    root = output_root or REPO_ROOT
    synth_dir = root / "data" / "synthetic"
    broken_dir = root / "data" / "fixtures" / "broken"
    expected_path = root / "data" / "expected_findings.csv"
    synth_dir.mkdir(parents=True, exist_ok=True)
    broken_dir.mkdir(parents=True, exist_ok=True)

    # 1. Build products.csv (50 valid SKUs + 1 duplicate P001 + 1 missing-category P997 = 52 rows)
    products_rows: List[Dict[str, Any]] = []
    for s in catalog:
        products_rows.append(
            {
                "product_id": s.product_id,
                "product_name": s.product_name,
                "category": s.category,
                "pack_size": s.pack_size,
                "shelf_life_days": s.shelf_life_days,
                "launch_date": s.launch_date.isoformat(),
            }
        )
    # Planted duplicate product_id in products.csv (flagged)
    products_rows.append(dict(products_rows[0]))
    # Planted missing required category row in products.csv (rejected)
    products_rows.append(
        {
            "product_id": "P997",
            "product_name": "Broken Category Item",
            "category": "",
            "pack_size": 10,
            "shelf_life_days": 180,
            "launch_date": "2026-01-01",
        }
    )

    # 2. Build inventory.csv (50 SKU rows + 1 unreadable numeric P998 = 51 rows)
    inventory_rows: List[Dict[str, Any]] = []
    for s in catalog:
        inventory_rows.append(
            {
                "product_id": s.product_id,
                "current_stock": "" if s.current_stock is None else int(s.current_stock),
                "reorder_level": int(s.reorder_level),
                "unit_cost": f"{s.unit_cost:.2f}",
                "lead_time_days": "" if s.lead_time_days is None else int(s.lead_time_days),
                "on_order_qty": int(s.on_order_qty),
            }
        )
    # Planted unreadable unit_cost row (rejected)
    inventory_rows.append(
        {
            "product_id": "P998",
            "current_stock": 20,
            "reorder_level": 10,
            "unit_cost": "oops",
            "lead_time_days": 5,
            "on_order_qty": 0,
        }
    )

    # 3. Build clean daily sales first so we can inject exact controlled faults
    all_dates = [START_DATE + timedelta(days=i) for i in range((END_DATE - START_DATE).days + 1)]
    total_days = len(all_dates)

    sales_rows: List[Dict[str, Any]] = []
    daily_qty_map: Dict[str, Dict[date, int]] = {s.product_id: {} for s in catalog}
    txn_counter = 100001

    for day_idx, cur_date in enumerate(all_dates):
        for s in catalog:
            lam = _daily_expected_rate(s, cur_date, day_idx, total_days)
            qty = _sample_daily_qty(s, cur_date, lam, rng)
            daily_qty_map[s.product_id][cur_date] = qty
            if qty <= 0:
                continue

            # Split multi-unit days into 1-2 realistic transactions (keep bulk spike single-line)
            if qty >= 6 and s.pattern not in ("bulk_spike_p018", "bulk_spike_p019") and rng.random() < 0.35:
                q1 = qty // 2
                q2 = qty - q1
                parts = [q1, q2]
            else:
                parts = [qty]

            for part_qty in parts:
                txn_id = f"TXN-{txn_counter}"
                txn_counter += 1
                val = round(part_qty * s.selling_price, 2)
                sales_rows.append(
                    {
                        "date": cur_date.isoformat(),
                        "product_id": s.product_id,
                        "quantity": part_qty,
                        "selling_price": f"{s.selling_price:.2f}",
                        "sales_value": f"{val:.2f}",
                        "transaction_id": txn_id,
                    }
                )

    # 4. Plant valid negative-quantity customer returns (4 accepted rows)
    return_skus = [("P037", "2026-10-12"), ("P038", "2026-10-28"), ("P039", "2026-11-11"), ("P040", "2026-12-02")]
    spec_by_id = {s.product_id: s for s in catalog}
    for pid, rdate_str in return_skus:
        s = spec_by_id[pid]
        ret_qty = -1
        ret_val = round(ret_qty * s.selling_price, 2)
        txn_id = f"TXN-{txn_counter}"
        txn_counter += 1
        sales_rows.append(
            {
                "date": rdate_str,
                "product_id": pid,
                "quantity": ret_qty,
                "selling_price": f"{s.selling_price:.2f}",
                "sales_value": f"{ret_val:.2f}",
                "transaction_id": txn_id,
            }
        )

    # 5. Plant 3 exact duplicate transaction_id rows (kept first, 3 flagged)
    dup_candidates = [r for r in sales_rows if r["product_id"] in ("P037", "P038", "P039") and int(r["quantity"]) > 0]
    for idx in range(3):
        clone = dict(dup_candidates[idx * 50])
        sales_rows.append(clone)

    # 6. Plant 3 sales_value != quantity * selling_price mismatches (flagged; forecasting uses quantity)
    for pid, mdate in [("P041", "2026-11-03"), ("P042", "2026-11-14"), ("P043", "2026-11-26")]:
        s = spec_by_id[pid]
        txn_id = f"TXN-{txn_counter}"
        txn_counter += 1
        wrong_val = round(2 * s.selling_price + 150.0, 2)
        sales_rows.append(
            {
                "date": mdate,
                "product_id": pid,
                "quantity": 2,
                "selling_price": f"{s.selling_price:.2f}",
                "sales_value": f"{wrong_val:.2f}",
                "transaction_id": txn_id,
            }
        )

    # 7. Plant 3 unknown product_id rows (P999, flagged and kept)
    for udate in ["2026-11-20", "2026-12-04", "2026-12-10"]:
        txn_id = f"TXN-{txn_counter}"
        txn_counter += 1
        sales_rows.append(
            {
                "date": udate,
                "product_id": "P999",
                "quantity": 3,
                "selling_price": "125.00",
                "sales_value": "375.00",
                "transaction_id": txn_id,
            }
        )

    # 8. Plant 3 unreadable / corrupt rows (rejected)
    rejected_sales = [
        {
            "date": "2026-99-99",
            "product_id": "P037",
            "quantity": 2,
            "selling_price": "52.00",
            "sales_value": "104.00",
            "transaction_id": f"TXN-{txn_counter}",
        },
        {
            "date": "2026-12-01",
            "product_id": "P038",
            "quantity": "bad_qty",
            "selling_price": "68.00",
            "sales_value": "136.00",
            "transaction_id": f"TXN-{txn_counter + 1}",
        },
        {
            "date": "",
            "product_id": "P039",
            "quantity": 1,
            "selling_price": "136.00",
            "sales_value": "136.00",
            "transaction_id": f"TXN-{txn_counter + 2}",
        },
    ]
    sales_rows.extend(rejected_sales)

    # Write CSV files
    _write_csv(
        synth_dir / "products.csv",
        ["product_id", "product_name", "category", "pack_size", "shelf_life_days", "launch_date"],
        products_rows,
    )
    _write_csv(
        synth_dir / "inventory.csv",
        ["product_id", "current_stock", "reorder_level", "unit_cost", "lead_time_days", "on_order_qty"],
        inventory_rows,
    )
    _write_csv(
        synth_dir / "sales.csv",
        ["date", "product_id", "quantity", "selling_price", "sales_value", "transaction_id"],
        sales_rows,
    )

    # Compute exact sales accounting totals for expected_findings.csv
    total_sales_rows = len(sales_rows)
    flagged_sales_count = 9  # 3 dup txn + 3 mismatch + 3 unknown product
    rejected_sales_count = 3
    accepted_sales_count = total_sales_rows - flagged_sales_count - rejected_sales_count

    raw_sales_value = round(sum(float(r["sales_value"]) for r in sales_rows), 2)
    rejected_sales_value = round(sum(float(r["sales_value"]) for r in rejected_sales), 2)
    loaded_sales_value = round(raw_sales_value - rejected_sales_value, 2)

    # Build expected_findings.csv
    findings_rows: List[Dict[str, Any]] = []
    for s in catalog:
        # Compute realized empirical metrics from clean daily map
        dates_sorted = sorted(daily_qty_map[s.product_id].keys())
        last_28 = [d for d in dates_sorted if (END_DATE - d).days < 28]
        prev_28 = [d for d in dates_sorted if 28 <= (END_DATE - d).days < 56]
        last_28_sum = sum(daily_qty_map[s.product_id][d] for d in last_28)
        prev_28_sum = sum(daily_qty_map[s.product_id][d] for d in prev_28)
        trend_pct = (
            round(((last_28_sum - prev_28_sum) / prev_28_sum) * 100.0, 2)
            if prev_28_sum > 0
            else 0.0
        )

        sale_days = [d for d, q in daily_qty_map[s.product_id].items() if q > 0]
        last_sale_date = max(sale_days) if sale_days else None
        days_since_last = (END_DATE - last_sale_date).days if last_sale_date else 999

        findings_rows.append(
            {
                "scope": "product",
                "target_id": s.product_id,
                "expected_status": s.expected_status,
                "expected_forecast_allowed": str(s.expected_forecast_allowed).lower(),
                "expected_confidence": s.expected_confidence,
                "expected_trend": s.expected_trend,
                "expected_seasonality": s.expected_seasonality,
                "expected_anomaly_date": s.expected_anomaly_date,
                "expected_stockout_flag": str(s.expected_stockout_flag).lower(),
                "expected_incomplete_flag": s.expected_incomplete_flag,
                "realized_last_28_units": last_28_sum,
                "realized_prev_28_units": prev_28_sum,
                "realized_trend_pct": trend_pct,
                "realized_days_since_last_sale": days_since_last,
                "notes": s.notes,
            }
        )

    # Add unknown product + file-level ingestion accounting findings
    findings_rows.extend(
        [
            {
                "scope": "unknown_product",
                "target_id": "P999",
                "expected_status": "Flagged Unknown",
                "expected_forecast_allowed": "false",
                "expected_confidence": "none",
                "expected_trend": "",
                "expected_seasonality": "",
                "expected_anomaly_date": "",
                "expected_stockout_flag": "false",
                "expected_incomplete_flag": "unknown_product",
                "realized_last_28_units": 9,
                "realized_prev_28_units": 0,
                "realized_trend_pct": 0.0,
                "realized_days_since_last_sale": 4,
                "notes": "3 sales rows for P999 absent from products/inventory",
            },
            {
                "scope": "ingestion_sales",
                "target_id": "sales.csv",
                "expected_status": "loaded",
                "expected_forecast_allowed": "",
                "expected_confidence": "",
                "expected_trend": "",
                "expected_seasonality": "",
                "expected_anomaly_date": "",
                "expected_stockout_flag": "",
                "expected_incomplete_flag": (
                    f"read={total_sales_rows};accepted={accepted_sales_count};"
                    f"flagged={flagged_sales_count};rejected={rejected_sales_count};"
                    f"raw_value={raw_sales_value:.2f};loaded_value={loaded_sales_value:.2f};"
                    f"rejected_value={rejected_sales_value:.2f};returns=4"
                ),
                "realized_last_28_units": total_sales_rows,
                "realized_prev_28_units": accepted_sales_count,
                "realized_trend_pct": raw_sales_value,
                "realized_days_since_last_sale": loaded_sales_value,
                "notes": "Strict row & rupee accounting for sales.csv",
            },
            {
                "scope": "ingestion_inventory",
                "target_id": "inventory.csv",
                "expected_status": "loaded",
                "expected_forecast_allowed": "",
                "expected_confidence": "",
                "expected_trend": "",
                "expected_seasonality": "",
                "expected_anomaly_date": "",
                "expected_stockout_flag": "",
                "expected_incomplete_flag": "read=51;accepted=47;flagged=3;rejected=1",
                "realized_last_28_units": 51,
                "realized_prev_28_units": 47,
                "realized_trend_pct": 3,
                "realized_days_since_last_sale": 1,
                "notes": "3 flagged (P048 blank stock, P049 blank L, P050 stock=-3); 1 rejected (P998 unit_cost='oops')",
            },
            {
                "scope": "ingestion_products",
                "target_id": "products.csv",
                "expected_status": "loaded",
                "expected_forecast_allowed": "",
                "expected_confidence": "",
                "expected_trend": "",
                "expected_seasonality": "",
                "expected_anomaly_date": "",
                "expected_stockout_flag": "",
                "expected_incomplete_flag": "read=52;accepted=50;flagged=1;rejected=1",
                "realized_last_28_units": 52,
                "realized_prev_28_units": 50,
                "realized_trend_pct": 1,
                "realized_days_since_last_sale": 1,
                "notes": "1 flagged duplicate P001; 1 rejected P997 missing category",
            },
        ]
    )

    _write_csv(
        expected_path,
        list(findings_rows[0].keys()),
        findings_rows,
    )

    # 9. Generate broken CSV test fixtures for F1/F7/F8 acceptance tests
    _generate_broken_fixtures(broken_dir)

    return {
        "products_rows": len(products_rows),
        "inventory_rows": len(inventory_rows),
        "sales_rows": total_sales_rows,
        "sales_accepted": accepted_sales_count,
        "sales_flagged": flagged_sales_count,
        "sales_rejected": rejected_sales_count,
        "raw_sales_value": raw_sales_value,
        "loaded_sales_value": loaded_sales_value,
    }


def _generate_broken_fixtures(broken_dir: Path) -> None:
    """Create edge-case CSV fixtures (empty, missing cols, mixed dates, renamed cols)."""
    # 1. Empty file (0 bytes)
    (broken_dir / "empty_sales.csv").write_text("", encoding="utf-8")

    # 2. Missing required column (no quantity column)
    _write_csv(
        broken_dir / "missing_col_sales.csv",
        ["date", "product_id", "selling_price", "sales_value"],
        [{"date": "2026-12-01", "product_id": "P001", "selling_price": "540.00", "sales_value": "1080.00"}],
    )

    # 3. Mixed date formats + text in numeric fields + blank lines
    _write_csv(
        broken_dir / "mixed_dates_bad_numbers_sales.csv",
        ["date", "product_id", "quantity", "selling_price", "sales_value", "transaction_id"],
        [
            {"date": "2026-12-01", "product_id": "P001", "quantity": "2", "selling_price": "540", "sales_value": "1080", "transaction_id": "M-1"},
            {"date": "02/12/2026", "product_id": "P001", "quantity": "3", "selling_price": "540", "sales_value": "1620", "transaction_id": "M-2"},
            {"date": "03-Dec-2026", "product_id": "P001", "quantity": "1", "selling_price": "540", "sales_value": "540", "transaction_id": "M-3"},
            {"date": "04/12/2026", "product_id": "P001", "quantity": "N/A", "selling_price": "540", "sales_value": "0", "transaction_id": "M-4"},
            {"date": "not-a-date", "product_id": "P001", "quantity": "2", "selling_price": "abc", "sales_value": "bad", "transaction_id": "M-5"},
        ],
    )

    # 4. Renamed columns (verifies judge CSV column mapping without code changes)
    _write_csv(
        broken_dir / "renamed_columns_sales.csv",
        ["txn_date", "sku_code", "units_sold", "mrp", "total_amt", "receipt_no"],
        [
            {"txn_date": "2026-12-01", "sku_code": "P001", "units_sold": "4", "mrp": "540.00", "total_amt": "2160.00", "receipt_no": "R-100"},
            {"txn_date": "2026-12-02", "sku_code": "P002", "units_sold": "6", "mrp": "148.00", "total_amt": "888.00", "receipt_no": "R-101"},
        ],
    )


def _write_csv(path: Path, fieldnames: List[str], rows: List[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    summary = generate_all()
    print("Generated StockSaathi Phase 1 synthetic dataset:")
    for k, v in summary.items():
        print(f"  {k}: {v}")
