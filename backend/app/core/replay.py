"""Time Machine counterfactual 30-day replay engine (Phase 4).

Enforces Non-Negotiable Rules 4 & 5:
  - Models train STRICTLY on sales with date <= cutoff_date (zero future leakage).
  - Both rules start with identical stock and lead times on cutoff_date.
  - Output is explicitly marked as a SIMULATION.
"""

from __future__ import annotations

import math
import sqlite3
from datetime import date, timedelta
from typing import Any, Dict, List, Optional

import numpy as np

from app.core.anomalies import detect_anomalies_and_clean
from app.core.decisions import compute_order_quantity
from app.core.forecasting import SkuSeriesInput, build_daily_series, run_competing_forecasts
from app.db.database import get_active_dataset_id


def _simulate_rule(
    *,
    actual_series: List[float],
    initial_stock: float,
    lead_time_days: int,
    pack_size: int,
    unit_cost: float,
    selling_price: float,
    mode: str,  # 'old_rule' | 'stocksaathi'
    reorder_level: float,
    daily_demand: float,
    daily_error: float,
) -> Dict[str, Any]:
    stock = float(initial_stock)
    pending_orders: Dict[int, int] = {}  # arrival_day_idx -> qty
    stockout_days = 0
    lost_sales_inr = 0.0
    daily_values: List[float] = []
    l_days = max(1, int(lead_time_days))
    ps = max(1, int(pack_size))

    for day_idx, demand_today in enumerate(actual_series):
        # 1. Receive shipments arriving today
        arrived = pending_orders.pop(day_idx, 0)
        stock += arrived

        # 2. Fulfill today's actual historical demand
        demand = max(0.0, float(demand_today))
        sold = min(stock, demand)
        unmet = max(0.0, demand - sold)
        stock -= sold

        if unmet > 1e-6:
            stockout_days += 1
            lost_sales_inr += unmet * selling_price

        daily_values.append(stock * unit_cost)

        # 3. Place replenishment order based strictly on current stock + open orders
        on_order = sum(pending_orders.values())
        order_qty = 0
        if mode == "old_rule":
            # Traditional fixed reorder-level rule: order fixed batch when stock + on_order <= ROL
            if stock + on_order <= reorder_level:
                batch_target = max(float(ps), float(reorder_level))
                order_qty = int(math.ceil(batch_target / ps) * ps)
        else:
            # StockSaathi reviews every R=7 days AND triggers immediate Critical alerts if cover < L
            rop = daily_demand * l_days + 1.65 * daily_error * math.sqrt(l_days)
            is_critical_now = (stock + on_order) < (daily_demand * l_days)
            if day_idx % 7 == 0 or is_critical_now or (stock + on_order <= rop and on_order == 0):
                _, order_qty = compute_order_quantity(
                    daily_demand=daily_demand,
                    daily_error=daily_error,
                    lead_time_days=l_days,
                    current_stock=stock,
                    on_order_qty=on_order,
                    pack_size=ps,
                    review_period_days=7,
                )

        if order_qty > 0:
            arrival_idx = day_idx + l_days
            pending_orders[arrival_idx] = pending_orders.get(arrival_idx, 0) + order_qty

    avg_inv_val = float(np.mean(daily_values)) if daily_values else 0.0
    return {
        "stockout_days": int(stockout_days),
        "lost_sales_inr": round(lost_sales_inr, 2),
        "avg_inventory_value_inr": round(avg_inv_val, 2),
    }


def run_time_machine_replay(
    conn: sqlite3.Connection,
    *,
    cutoff_date_str: str,
    replay_days: int = 30,
) -> Optional[Dict[str, Any]]:
    """Train strictly on data <= cutoff_date and replay the next replay_days under both rules."""
    ds_id = get_active_dataset_id(conn)
    if ds_id is None:
        return None

    ds = conn.execute("SELECT * FROM datasets WHERE id = ?", (ds_id,)).fetchone()
    if not ds or not ds["has_sales"] or not ds["has_inventory"]:
        return None

    cutoff_date = date.fromisoformat(cutoff_date_str)
    last_sales_date = date.fromisoformat(ds["last_sales_date"])
    if cutoff_date + timedelta(days=replay_days) > last_sales_date:
        raise ValueError(
            f"Cutoff {cutoff_date_str} + {replay_days} days exceeds final sales date {last_sales_date.isoformat()}."
        )

    # Load ONLY daily sales <= cutoff_date for model training (strict zero future leakage)
    pre_rows = conn.execute(
        """
        SELECT product_id, date, quantity_sold, avg_selling_price
        FROM sales_daily
        WHERE dataset_id = ? AND date <= ?
        ORDER BY date ASC
        """,
        (ds_id, cutoff_date.isoformat()),
    ).fetchall()
    if not pre_rows:
        raise ValueError(f"No sales history found on or before {cutoff_date_str}.")

    by_prod_pre: Dict[str, Dict[date, float]] = {}
    pre_price_by_pid: Dict[str, float] = {}
    pre_dates_all: List[date] = []
    for r in pre_rows:
        pid = r["product_id"]
        d_obj = date.fromisoformat(r["date"])
        pre_dates_all.append(d_obj)
        by_prod_pre.setdefault(pid, {})[d_obj] = float(r["quantity_sold"])
        pre_price_by_pid[pid] = float(r["avg_selling_price"])

    dataset_min_date = min(pre_dates_all)
    if (cutoff_date - dataset_min_date).days + 1 < 21:
        raise ValueError("Need at least 21 days of sales history before the cutoff date.")

    prod_rows = conn.execute(
        "SELECT * FROM products WHERE dataset_id = ? AND is_archived = 0 AND is_unknown_placeholder = 0 ORDER BY product_id ASC",
        (ds_id,),
    ).fetchall()
    inv_rows = conn.execute("SELECT * FROM inventory WHERE dataset_id = ?", (ds_id,)).fetchall()
    inv_by_pid = {r["product_id"]: dict(r) for r in inv_rows}

    sku_inputs: List[SkuSeriesInput] = []
    eligible_meta: Dict[str, Dict[str, Any]] = {}

    for prod in prod_rows:
        pid = prod["product_id"]
        inv = inv_by_pid.get(pid)
        if not inv or float(inv["unit_cost"] or 0.0) <= 0:
            continue
        if inv["current_stock"] is not None and float(inv["current_stock"]) < 0:
            continue

        launch_d = date.fromisoformat(prod["launch_date"]) if prod["launch_date"] else None
        if launch_d and launch_d > cutoff_date:
            continue

        dmap = by_prod_pre.get(pid, {})
        if not dmap:
            continue
        first_sale = min(dmap.keys())
        eff_start = (
            min(launch_d, first_sale)
            if (launch_d is not None and launch_d >= dataset_min_date)
            else (min(dataset_min_date, first_sale) if launch_d is not None else first_sale)
        )
        dates_pre, raw_pre = build_daily_series(dmap, eff_start, cutoff_date)
        if len(raw_pre) < 14:
            continue

        # Skip Dead items that had 0 sales in last 90 days before cutoff
        if float(np.sum(raw_pre[-min(90, len(raw_pre)) :])) <= 0:
            continue

        anom_pre = detect_anomalies_and_clean(dates_pre, raw_pre, current_stock=None)
        selling_price = pre_price_by_pid.get(pid, 0.0)
        if selling_price <= 0:
            continue

        sku_inputs.append(
            SkuSeriesInput(
                product_id=pid,
                category=prod["category"],
                selling_price=selling_price,
                dates=dates_pre,
                cleaned_values=anom_pre.cleaned_values,
                censored_mask=anom_pre.censored_mask,
            )
        )
        eligible_meta[pid] = {
            "product_name": prod["product_name"],
            "pack_size": int(prod["pack_size"] or 1),
            "reorder_level": float(inv["reorder_level"] or 0.0),
            "unit_cost": float(inv["unit_cost"]),
            "lead_time_days": int(inv["lead_time_days"] or 7),
            "selling_price": selling_price,
            "pre_avg_daily": float(np.mean(anom_pre.cleaned_values[-min(28, len(anom_pre.cleaned_values)) :])),
        }

    if not sku_inputs:
        raise ValueError("No eligible products with sufficient pre-cutoff history to replay.")

    # Train models ONLY on <= cutoff_date
    fc_map = run_competing_forecasts(sku_inputs, horizon_days=14)

    # Fetch actual realized demand in replay window (cutoff_date + 1 .. cutoff_date + replay_days)
    replay_start = cutoff_date + timedelta(days=1)
    replay_end = cutoff_date + timedelta(days=replay_days)
    fut_rows = conn.execute(
        """
        SELECT product_id, date, quantity_sold
        FROM sales_daily
        WHERE dataset_id = ? AND date >= ? AND date <= ?
        """,
        (ds_id, replay_start.isoformat(), replay_end.isoformat()),
    ).fetchall()

    actual_by_pid_date: Dict[str, Dict[date, float]] = {}
    for r in fut_rows:
        actual_by_pid_date.setdefault(r["product_id"], {})[date.fromisoformat(r["date"])] = float(
            r["quantity_sold"]
        )

    replay_dates = [replay_start + timedelta(days=i) for i in range(replay_days)]

    old_total_stockout_days = 0
    old_total_lost = 0.0
    old_total_avg_inv = 0.0

    ss_total_stockout_days = 0
    ss_total_lost = 0.0
    ss_total_avg_inv = 0.0

    per_product: List[Dict[str, Any]] = []

    for pid, meta in eligible_meta.items():
        fc = fc_map[pid]
        if not fc.forecast_allowed or fc.daily_demand is None or fc.daily_error is None:
            continue

        actual_series = [actual_by_pid_date.get(pid, {}).get(d, 0.0) for d in replay_dates]
        # Identical starting stock for both rules on cutoff_date
        initial_stock = float(
            max(
                meta["reorder_level"],
                round(meta["pre_avg_daily"] * meta["lead_time_days"]),
            )
        )

        old_sim = _simulate_rule(
            actual_series=actual_series,
            initial_stock=initial_stock,
            lead_time_days=meta["lead_time_days"],
            pack_size=meta["pack_size"],
            unit_cost=meta["unit_cost"],
            selling_price=meta["selling_price"],
            mode="old_rule",
            reorder_level=meta["reorder_level"],
            daily_demand=fc.daily_demand,
            daily_error=fc.daily_error,
        )
        ss_sim = _simulate_rule(
            actual_series=actual_series,
            initial_stock=initial_stock,
            lead_time_days=meta["lead_time_days"],
            pack_size=meta["pack_size"],
            unit_cost=meta["unit_cost"],
            selling_price=meta["selling_price"],
            mode="stocksaathi",
            reorder_level=meta["reorder_level"],
            daily_demand=fc.daily_demand,
            daily_error=fc.daily_error,
        )

        old_total_stockout_days += old_sim["stockout_days"]
        old_total_lost += old_sim["lost_sales_inr"]
        old_total_avg_inv += old_sim["avg_inventory_value_inr"]

        ss_total_stockout_days += ss_sim["stockout_days"]
        ss_total_lost += ss_sim["lost_sales_inr"]
        ss_total_avg_inv += ss_sim["avg_inventory_value_inr"]

        if ss_sim["lost_sales_inr"] < old_sim["lost_sales_inr"] - 1e-2:
            winner = "stocksaathi"
        elif old_sim["lost_sales_inr"] < ss_sim["lost_sales_inr"] - 1e-2:
            winner = "old_rule"
        elif ss_sim["stockout_days"] < old_sim["stockout_days"]:
            winner = "stocksaathi"
        elif old_sim["stockout_days"] < ss_sim["stockout_days"]:
            winner = "old_rule"
        else:
            winner = "tie"

        per_product.append(
            {
                "product_id": pid,
                "product_name": meta["product_name"],
                "old_lost_sales_inr": old_sim["lost_sales_inr"],
                "stocksaathi_lost_sales_inr": ss_sim["lost_sales_inr"],
                "old_stockout_days": old_sim["stockout_days"],
                "stocksaathi_stockout_days": ss_sim["stockout_days"],
                "winner": winner,
            }
        )

    per_product.sort(
        key=lambda x: -(abs(x["old_lost_sales_inr"] - x["stocksaathi_lost_sales_inr"]))
    )

    return {
        "cutoff_date": cutoff_date_str,
        "replay_days": replay_days,
        "is_simulation": True,
        "simulation_label": (
            f"SIMULATION ONLY — Models trained strictly on data <= {cutoff_date_str} "
            f"and replayed across {replay_start.isoformat()} to {replay_end.isoformat()}"
        ),
        "old_rule": {
            "stockout_days": old_total_stockout_days,
            "lost_sales_inr": round(old_total_lost, 2),
            "avg_inventory_value_inr": round(old_total_avg_inv, 2),
        },
        "stocksaathi": {
            "stockout_days": ss_total_stockout_days,
            "lost_sales_inr": round(ss_total_lost, 2),
            "avg_inventory_value_inr": round(ss_total_avg_inv, 2),
        },
        "per_product": per_product,
    }
