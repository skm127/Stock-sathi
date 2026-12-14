"""Money Planner (pack-level budget optimization) and Shock Test simulation."""

from __future__ import annotations

import sqlite3
from datetime import date
from typing import Any, Dict, List, Optional

from app.core.decisions import evaluate_product_decision
from app.core.ingestion import query_actions


def compute_purchase_plan(
    conn: sqlite3.Connection,
    *,
    budget: float,
    subtract_dues: bool = False,
    demand_uplift_pct: float = 0.0,
    extra_lead_days: int = 0,
) -> Optional[Dict[str, Any]]:
    """Allocate weekly budget across packs ranked by margin protected per rupee spent."""
    actions_data = query_actions(conn)
    if actions_data is None:
        return None

    ds_id = actions_data["dataset_id"]
    ref_date_str = actions_data["last_sales_date"]
    ref_date = date.fromisoformat(ref_date_str) if ref_date_str else date.today()

    dues_deducted = 0.0
    if subtract_dues:
        row = conn.execute(
            """
            SELECT COALESCE(SUM(amount), 0.0) AS due_sum
            FROM dues
            WHERE dataset_id = ? AND direction = 'to_pay' AND is_settled = 0
            """,
            (ds_id,),
        ).fetchone()
        dues_deducted = round(float(row["due_sum"] or 0.0), 2)

    effective_budget = round(max(0.0, float(budget) - dues_deducted), 2)
    is_shock = (abs(demand_uplift_pct) > 1e-6) or (extra_lead_days != 0)

    candidates: List[Dict[str, Any]] = []
    for item in actions_data["items"]:
        if item["stock_advice_disabled"] or not item["forecast_allowed"]:
            continue
        if item["status"] in ("Dead", "Slow", "Insufficient Data", "Forecast Only", "Needs Stock Count"):
            continue
        if item["unit_cost"] <= 0:
            continue

        if is_shock:
            d_shock = (item["daily_demand"] or 0.0) * (1.0 + demand_uplift_pct / 100.0)
            l_shock = max(1, int(item["lead_time_days"]) + int(extra_lead_days))
            dec = evaluate_product_decision(
                product_id=item["product_id"],
                product_name=item["product_name"],
                reference_date=ref_date,
                daily_demand=d_shock,
                daily_error=item["daily_error"] or 0.0,
                forecast_allowed=True,
                confidence=item["confidence"],
                insufficient_reason=None,
                days_since_last_sale=item["days_since_last_sale"],
                selling_price=item["selling_price"],
                pack_size=item["pack_size"],
                has_inventory_data=True,
                current_stock=item["current_stock"],
                reorder_level=item["file_reorder_level"],
                unit_cost=item["unit_cost"],
                lead_time_days=l_shock,
                lead_time_assumed=item["lead_time_assumed"],
                on_order_qty=item["on_order_qty"],
            )
            status = dec.status
            rec_qty = dec.recommended_order_qty
            order_by_date = dec.order_by_date
            explanation = dec.explanation_text
        else:
            status = item["status"]
            rec_qty = item["recommended_order_qty"]
            order_by_date = item["order_by_date"]
            explanation = item["explanation_text"]

        if status not in ("Critical", "Reorder") or rec_qty <= 0:
            continue

        pack_size = max(1, int(item["pack_size"]))
        unit_cost = float(item["unit_cost"])
        selling_price = float(item["selling_price"])
        margin_per_unit = max(0.0, selling_price - unit_cost)
        packs_needed = max(1, (rec_qty + pack_size - 1) // pack_size)

        candidates.append(
            {
                "product_id": item["product_id"],
                "product_name": item["product_name"],
                "category": item["category"],
                "status": status,
                "pack_size": pack_size,
                "packs_needed": packs_needed,
                "unit_cost": unit_cost,
                "selling_price": selling_price,
                "margin_per_unit": margin_per_unit,
                "order_by_date": order_by_date,
                "explanation_text": explanation,
            }
        )

    # Expand into individual packs ranked by margin protected per rupee spent
    # Critical items get a tiny tie-breaker priority if margin/rupee is equal
    pack_units: List[Dict[str, Any]] = []
    for c in candidates:
        pack_cost = round(c["pack_size"] * c["unit_cost"], 2)
        pack_margin = round(c["pack_size"] * c["margin_per_unit"], 2)
        margin_per_rupee = (c["margin_per_unit"] / c["unit_cost"]) if c["unit_cost"] > 0 else 0.0
        urgency_bonus = 0.05 if c["status"] == "Critical" else 0.0
        for p_idx in range(c["packs_needed"]):
            # Earlier packs of a SKU protect acute risk slightly ahead of trailing safety packs
            decay = 1.0 - (p_idx * 0.01)
            pack_units.append(
                {
                    "product_id": c["product_id"],
                    "pack_cost": pack_cost,
                    "pack_margin": pack_margin,
                    "margin_per_rupee": round(margin_per_rupee, 4),
                    "score": (margin_per_rupee + urgency_bonus) * decay,
                }
            )

    pack_units.sort(key=lambda x: (-x["score"], x["pack_cost"]))

    remaining = effective_budget
    bought_packs_by_pid: Dict[str, int] = {}
    for pu in pack_units:
        if round(pu["pack_cost"] * 100) <= round(remaining * 100):
            pid = pu["product_id"]
            bought_packs_by_pid[pid] = bought_packs_by_pid.get(pid, 0) + 1
            remaining = round(max(0.0, remaining - pu["pack_cost"]), 2)

    buy_now: List[Dict[str, Any]] = []
    can_wait: List[Dict[str, Any]] = []
    spent = 0.0
    total_margin_protected = 0.0
    sales_at_risk_waiting = 0.0

    for c in candidates:
        pid = c["product_id"]
        packs_bought = bought_packs_by_pid.get(pid, 0)
        packs_waiting = c["packs_needed"] - packs_bought
        mpr = round((c["margin_per_unit"] / c["unit_cost"]) if c["unit_cost"] > 0 else 0.0, 4)

        if packs_bought > 0:
            qty_bought = packs_bought * c["pack_size"]
            cost_bought = round(qty_bought * c["unit_cost"], 2)
            margin_bought = round(qty_bought * c["margin_per_unit"], 2)
            spent += cost_bought
            total_margin_protected += margin_bought
            buy_now.append(
                {
                    "product_id": pid,
                    "product_name": c["product_name"],
                    "category": c["category"],
                    "status": c["status"],
                    "recommended_order_qty": qty_bought,
                    "pack_size": c["pack_size"],
                    "packs_ordered": packs_bought,
                    "unit_cost": c["unit_cost"],
                    "total_cost": cost_bought,
                    "margin_protected": margin_bought,
                    "margin_per_rupee": mpr,
                    "order_by_date": c["order_by_date"],
                    "explanation_text": c["explanation_text"],
                }
            )

        if packs_waiting > 0:
            qty_wait = packs_waiting * c["pack_size"]
            cost_wait = round(qty_wait * c["unit_cost"], 2)
            margin_wait = round(qty_wait * c["margin_per_unit"], 2)
            sales_at_risk_waiting += qty_wait * c["selling_price"]
            can_wait.append(
                {
                    "product_id": pid,
                    "product_name": c["product_name"],
                    "category": c["category"],
                    "status": c["status"],
                    "recommended_order_qty": qty_wait,
                    "pack_size": c["pack_size"],
                    "packs_ordered": packs_waiting,
                    "unit_cost": c["unit_cost"],
                    "total_cost": cost_wait,
                    "margin_protected": margin_wait,
                    "margin_per_rupee": mpr,
                    "order_by_date": c["order_by_date"],
                    "explanation_text": c["explanation_text"],
                }
            )

    buy_now.sort(key=lambda x: (-x["margin_per_rupee"], -x["margin_protected"]))
    can_wait.sort(key=lambda x: (-x["margin_protected"], -x["margin_per_rupee"]))

    spent = round(spent, 2)
    remaining_budget = round(max(0.0, effective_budget - spent), 2)

    return {
        "budget": round(float(budget), 2),
        "dues_deducted": dues_deducted,
        "effective_budget": effective_budget,
        "spent": spent,
        "remaining_budget": remaining_budget,
        "total_margin_protected": round(total_margin_protected, 2),
        "sales_at_risk_waiting": round(sales_at_risk_waiting, 2),
        "shock_applied": (
            {"demand_uplift_pct": demand_uplift_pct, "extra_lead_days": extra_lead_days}
            if is_shock
            else None
        ),
        "buy_now": buy_now,
        "can_wait": can_wait,
    }
