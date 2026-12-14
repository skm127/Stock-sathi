"""Price Watch, Margin Guard, Buy More/Less Hints, and Expiry Alerts.

Compares each SKU's latest supplier cost against its prior cost and a saved dated
Indian retail price snapshot (13 Dec 2026 DoCA & Nov 2026 MoSPI CPI).
All arithmetic is deterministic in Python; explicit disclaimers distinguish
observed trends from forecasts and national averages from local mandi rates.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.data_paths import resolve_data_file
from app.core.ingestion import query_actions
from app.db.database import get_active_dataset_id

DEFAULT_SNAPSHOT: Dict[str, Any] = {
    "as_of_date": "2026-12-13",
    "prepared_date": "2026-12-14",
    "headline": "Retail inflation 6.17% YoY, Food inflation 9.04% YoY (MoSPI Nov 2026)",
    "source": "Department of Consumer Affairs (fcainfoweb.nic.in) & MoSPI",
    "disclaimers": [
        "A trend is not a price forecast.",
        "National averages can differ from local mandi rates.",
    ],
    "macro": {"retail_cpi_yoy_pct": 6.17, "food_cpi_yoy_pct": 9.04},
    "commodities": [
        {
            "id": "atta",
            "label": "Atta (Whole Wheat Flour)",
            "avg_retail_price_per_kg": 38.43,
            "unit_label": "per kg",
            "yoy_change_pct": 6.2,
            "trend": "rising",
            "keywords": ["atta", "whole wheat"],
        },
        {
            "id": "sugar",
            "label": "Sugar",
            "avg_retail_price_per_kg": 60.65,
            "unit_label": "per kg",
            "yoy_change_pct": 33.0,
            "trend": "rising",
            "keywords": ["sugar", "chini"],
        },
        {
            "id": "onion",
            "label": "Onion",
            "avg_retail_price_per_kg": 46.15,
            "unit_label": "per kg",
            "yoy_change_pct": 118.0,
            "trend": "rising",
            "keywords": ["onion", "pyaz", "kanda"],
        },
        {
            "id": "mustard_oil",
            "label": "Mustard oil, packed",
            "avg_retail_price_per_kg": 224.84,
            "unit_label": "per kg/L",
            "yoy_change_pct": 11.5,
            "trend": "rising",
            "keywords": ["mustard oil", "kachi ghani"],
        },
        {
            "id": "soya_oil",
            "label": "Soya / Cooking oil, packed",
            "avg_retail_price_per_kg": 169.28,
            "unit_label": "per kg/L",
            "yoy_change_pct": 9.0,
            "trend": "rising",
            "keywords": ["soya oil", "sunflower oil", "refined oil", "cooking oil"],
        },
        {
            "id": "tomato",
            "label": "Tomato",
            "avg_retail_price_per_kg": None,
            "unit_label": "per kg",
            "yoy_change_pct": -19.0,
            "trend": "falling",
            "keywords": ["tomato"],
        },
        {
            "id": "potato",
            "label": "Potato",
            "avg_retail_price_per_kg": None,
            "unit_label": "per kg",
            "yoy_change_pct": -17.0,
            "trend": "falling",
            "keywords": ["fresh potato", "potato 1kg", "potato 2kg", "potatoes"],
        },
    ],
}


def load_saved_price_snapshot() -> Dict[str, Any]:
    """Load the saved dated price snapshot JSON (never calls live external feeds)."""
    snap_path: Path = resolve_data_file("market", "price_snapshot_2026_12_13.json")
    if snap_path.exists():
        try:
            return json.loads(snap_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            pass
    return DEFAULT_SNAPSHOT


def match_commodity_benchmark(
    product_name: str,
    commodities: List[Dict[str, Any]],
) -> Optional[Dict[str, Any]]:
    """Match an inventory product name against saved DoCA/MoSPI commodity benchmarks."""
    pname = (product_name or "").strip().lower()
    if not pname:
        return None
    for comm in commodities:
        for kw in comm.get("keywords", []):
            if kw.lower() in pname:
                return comm
    return None


def compute_price_watch(conn: sqlite3.Connection) -> Optional[Dict[str, Any]]:
    """Evaluate cost movements, Margin Guard selling-price caps (<= MRP), buy hints & expiry risks."""
    actions = query_actions(conn)
    if actions is None:
        return None

    ds_id = actions["dataset_id"]
    ref_date = (
        date.fromisoformat(actions["last_sales_date"])
        if actions.get("last_sales_date")
        else date.today()
    )
    snap = load_saved_price_snapshot()
    commodities: List[Dict[str, Any]] = snap.get("commodities", [])

    # Fetch extra product & inventory fields (shelf_life_days, mrp, prev_unit_cost, expiry_date)
    meta_rows = conn.execute(
        """
        SELECT p.product_id, p.shelf_life_days, inv.mrp, inv.prev_unit_cost, inv.expiry_date
        FROM products p
        LEFT JOIN inventory inv
          ON inv.dataset_id = p.dataset_id AND inv.product_id = p.product_id
        WHERE p.dataset_id = ? AND p.is_archived = 0
        """,
        (ds_id,),
    ).fetchall()
    meta_by_pid = {r["product_id"]: dict(r) for r in meta_rows}

    # Recent recorded bill cost changes
    hist_rows = conn.execute(
        """
        SELECT product_id, old_cost, new_cost, mrp, recorded_at, source
        FROM price_history
        WHERE dataset_id = ?
        ORDER BY id DESC
        LIMIT 30
        """,
        (ds_id,),
    ).fetchall()

    watch_items: List[Dict[str, Any]] = []
    expiry_alerts: List[Dict[str, Any]] = []

    cost_spikes = 0
    margin_squeezed = 0
    buy_early_count = 0
    small_lots_count = 0
    expiry_risk_count = 0

    for it in actions["items"]:
        pid = it["product_id"]
        meta = meta_by_pid.get(pid, {})
        shelf_life = int(meta["shelf_life_days"]) if meta.get("shelf_life_days") is not None else None
        mrp = float(meta["mrp"]) if meta.get("mrp") is not None else None
        prev_cost = float(meta["prev_unit_cost"]) if meta.get("prev_unit_cost") is not None else None

        unit_cost = float(it.get("unit_cost") or 0.0)
        selling_price = float(it.get("selling_price") or 0.0)
        days_of_cover = it.get("days_of_cover")

        cost_change_pct = 0.0
        if prev_cost is not None and prev_cost > 0 and unit_cost > 0:
            cost_change_pct = round(((unit_cost - prev_cost) / prev_cost) * 100.0, 1)
        if cost_change_pct >= 5.0:
            cost_spikes += 1

        bench = match_commodity_benchmark(it["product_name"], commodities)
        market_yoy = float(bench["yoy_change_pct"]) if bench and bench.get("yoy_change_pct") is not None else None
        market_avg = bench.get("avg_retail_price_per_kg") if bench else None
        market_trend = bench.get("trend") if bench else None

        # Margin math & Margin Guard (suggested selling price NEVER above MRP)
        current_margin_rs = round(selling_price - unit_cost, 2) if (selling_price > 0 and unit_cost > 0) else 0.0
        current_margin_pct = (
            round((current_margin_rs / selling_price) * 100.0, 1)
            if selling_price > 0 and unit_cost > 0
            else 0.0
        )

        # Effective trend for directional decision: supplier cost move takes priority, else market trend
        effective_trend_pct = (
            cost_change_pct
            if abs(cost_change_pct) >= 3.0
            else (market_yoy if market_yoy is not None else 0.0)
        )

        suggested_price: Optional[float] = None
        guard_status = "healthy"
        guard_note = "Margin is healthy at current supplier cost."

        if selling_price > 0 and unit_cost > 0:
            if unit_cost >= selling_price:
                guard_status = "loss"
                target_p = round(unit_cost * 1.12, 2)
                if mrp is not None:
                    suggested_price = round(min(mrp, target_p), 2)
                    guard_note = (
                        f"Cost Rs {unit_cost:g} meets/exceeds selling price Rs {selling_price:g}. "
                        f"Suggested price capped at Rs {suggested_price:g} (never above MRP Rs {mrp:g})."
                    )
                else:
                    suggested_price = target_p
                    guard_note = (
                        f"Negative/zero margin at cost Rs {unit_cost:g}. "
                        f"Suggested Rs {suggested_price:g} (+12%) — confirm MRP ceiling before updating."
                    )
                margin_squeezed += 1
            elif cost_change_pct >= 4.0 and prev_cost is not None:
                guard_status = "squeeze"
                old_margin_rs = max(0.0, selling_price - prev_cost)
                raw_target = round(unit_cost + old_margin_rs, 2)
                if mrp is not None:
                    suggested_price = round(min(mrp, raw_target), 2)
                    guard_note = (
                        f"Cost rose +{cost_change_pct:.1f}% (Rs {prev_cost:g} -> Rs {unit_cost:g}). "
                        f"Suggest Rs {suggested_price:g} (strictly <= MRP Rs {mrp:g}); new margin Rs {round(suggested_price - unit_cost, 2):g}."
                    )
                else:
                    suggested_price = raw_target
                    guard_note = (
                        f"Cost rose +{cost_change_pct:.1f}% (Rs {prev_cost:g} -> Rs {unit_cost:g}). "
                        f"Suggest Rs {suggested_price:g} to protect Rs {old_margin_rs:g} margin — set MRP to cap."
                    )
                margin_squeezed += 1
            elif current_margin_pct < 8.0 or (market_yoy is not None and market_yoy >= 25.0):
                guard_status = "watch"
                raw_target = round(max(selling_price, unit_cost * 1.12), 2)
                if mrp is not None:
                    suggested_price = round(min(mrp, raw_target), 2)
                    guard_note = (
                        f"Thin/pressured margin ({current_margin_pct:.1f}%). "
                        f"Max safe price within MRP Rs {mrp:g} is Rs {suggested_price:g}."
                    )
                else:
                    suggested_price = raw_target
                    guard_note = (
                        f"National commodity up {market_yoy:+.1f}% YoY" if market_yoy else "Low margin watch"
                    ) + f"; review MRP before raising above Rs {selling_price:g}."
                margin_squeezed += 1

        # Expiry Risk & Buy More or Less Hint
        is_expiry_risk = False
        buy_signal = "normal"
        buy_hint = "Steady cost; order standard Reorder Point quantities."

        cur_stock_val = float(it["current_stock"]) if it.get("current_stock") is not None else 0.0
        daily_d = float(it.get("daily_demand") or 0.0)
        exp_date_str = meta.get("expiry_date")
        days_to_exp: Optional[int] = None
        if exp_date_str:
            try:
                days_to_exp = (date.fromisoformat(exp_date_str) - ref_date).days
            except ValueError:
                days_to_exp = None

        explicit_expiry_urgent = days_to_exp is not None and days_to_exp <= 30 and cur_stock_val > 0
        # Only flag shelf-life risk on real active velocity (avoid false 999d cover sentinel alerts on long-life dead stock)
        active_cover_over_shelf = (
            shelf_life is not None
            and shelf_life <= 365
            and daily_d > 0.05
            and days_of_cover is not None
            and float(days_of_cover) < 999.0
            and float(days_of_cover) > shelf_life * 0.75
            and cur_stock_val > 0
        )
        perishable_idle_risk = (
            shelf_life is not None
            and shelf_life <= 180
            and cur_stock_val > 0
            and it.get("days_since_last_sale") is not None
            and int(it["days_since_last_sale"]) >= int(shelf_life * 0.5)
        )

        if explicit_expiry_urgent or active_cover_over_shelf or perishable_idle_risk:
            over_shelf = (days_to_exp is not None and days_to_exp <= 10) or (
                shelf_life is not None and days_of_cover is not None and float(days_of_cover) < 999.0 and float(days_of_cover) > shelf_life
            )
            is_expiry_risk = True
            expiry_risk_count += 1
            buy_signal = "expiry_watch"
            safe_days = max(1, days_to_exp) if days_to_exp is not None else max(1, shelf_life or 30)
            at_risk_units = max(0, int(round(cur_stock_val - (daily_d * safe_days))))
            if days_to_exp is not None and days_to_exp <= 0:
                at_risk_units = int(round(cur_stock_val))
            elif at_risk_units == 0 and days_to_exp is not None and days_to_exp <= 14:
                at_risk_units = int(round(cur_stock_val))
            elif at_risk_units == 0 and perishable_idle_risk:
                at_risk_units = int(round(cur_stock_val))
            at_risk_cost = round(at_risk_units * max(0.0, unit_cost), 2)
            base_sp = selling_price if selling_price > 0 else unit_cost * 1.15
            if days_to_exp is not None and days_to_exp <= 7:
                rescue_price = max(round(unit_cost * 0.9, 2), round(base_sp * 0.7, 2))
            else:
                rescue_price = max(round(unit_cost, 2), round(base_sp * 0.85, 2))

            if explicit_expiry_urgent:
                exp_label = "EXPIRED" if (days_to_exp or 0) <= 0 else f"expires in {days_to_exp}d ({exp_date_str})"
                buy_hint = (
                    f"Batch {exp_label}: ~{at_risk_units} units (Rs {at_risk_cost:,.0f}) at risk. "
                    f"Paused new orders; clear now at Rs {rescue_price:g}."
                )
            elif perishable_idle_risk:
                buy_hint = (
                    f"Perishable {shelf_life}d shelf life with {it.get('days_since_last_sale')}d idle "
                    f"(~{at_risk_units} pcs, Rs {at_risk_cost:,.0f}). Clear at Rs {rescue_price:g}."
                )
            else:
                severity_txt = "exceeds" if over_shelf else "nears"
                buy_hint = (
                    f"Expiry risk: ~{round(float(days_of_cover or 0))}d cover {severity_txt} {shelf_life}d shelf life "
                    f"(~{at_risk_units} units, Rs {at_risk_cost:,.0f}). Clear at Rs {rescue_price:g}."
                )
            expiry_alerts.append(
                {
                    "product_id": pid,
                    "product_name": it["product_name"],
                    "category": it["category"],
                    "current_stock": it["current_stock"],
                    "days_of_cover": round(float(days_of_cover or 0.0), 1),
                    "shelf_life_days": shelf_life,
                    "expiry_date": exp_date_str,
                    "days_to_expiry": days_to_exp,
                    "at_risk_units": at_risk_units,
                    "at_risk_cost": at_risk_cost,
                    "rescue_price": rescue_price,
                    "severity": "critical" if over_shelf else "warning",
                    "action_hint": buy_hint,
                }
            )
        elif effective_trend_pct >= 8.0:
            buy_early_count += 1
            buy_signal = "buy_early"
            if shelf_life is not None and shelf_life < 45:
                buy_hint = (
                    f"Rising price trend (+{effective_trend_pct:.1f}%), but short {shelf_life}d shelf life — "
                    "keep lots small to avoid spoilage."
                )
            else:
                buy_hint = (
                    f"Rising price trend (+{effective_trend_pct:.1f}%): consider buying slightly earlier within cash budget, "
                    f"{shelf_life or 'pack'}d shelf life & local stock limits."
                )
        elif effective_trend_pct <= -8.0:
            small_lots_count += 1
            buy_signal = "small_lots"
            buy_hint = (
                f"Falling price trend ({effective_trend_pct:.1f}%): buy smaller lots so old, costlier stock does not pile up."
            )

        # Include SKUs that are interesting to Price Watch (matched benchmark, cost change, low margin, or buy signal)
        if (
            bench is not None
            or cost_change_pct != 0.0
            or guard_status != "healthy"
            or buy_signal != "normal"
            or mrp is not None
        ):
            watch_items.append(
                {
                    "product_id": pid,
                    "product_name": it["product_name"],
                    "category": it["category"],
                    "pack_size": it["pack_size"],
                    "shelf_life_days": shelf_life,
                    "unit_cost": round(unit_cost, 2),
                    "prev_unit_cost": round(prev_cost, 2) if prev_cost is not None else None,
                    "cost_change_pct": cost_change_pct,
                    "selling_price": round(selling_price, 2),
                    "mrp": round(mrp, 2) if mrp is not None else None,
                    "suggested_selling_price": suggested_price,
                    "current_margin_rs": current_margin_rs,
                    "current_margin_pct": current_margin_pct,
                    "guard_status": guard_status,
                    "guard_note": guard_note,
                    "matched_commodity": bench["label"] if bench else None,
                    "market_avg_price": market_avg,
                    "market_yoy_pct": market_yoy,
                    "market_trend": market_trend,
                    "buy_signal": buy_signal,
                    "buy_hint": buy_hint,
                    "is_expiry_risk": is_expiry_risk,
                }
            )

    priority_rank = {"loss": 0, "squeeze": 1, "watch": 2, "healthy": 3}
    watch_items.sort(
        key=lambda x: (
            priority_rank.get(x["guard_status"], 9),
            0 if x["is_expiry_risk"] else 1,
            -abs(x["cost_change_pct"]),
            -abs(x["market_yoy_pct"] or 0.0),
        )
    )
    expiry_alerts.sort(
        key=lambda e: (
            0 if e["severity"] == "critical" else 1,
            e["days_to_expiry"] if e.get("days_to_expiry") is not None else 9999,
            -(e["days_of_cover"] / max(1, e.get("shelf_life_days") or 30)),
        )
    )

    return {
        "dataset_id": ds_id,
        "as_of_date": snap.get("as_of_date", "2026-12-13"),
        "source": snap.get("source", "Department of Consumer Affairs & MoSPI"),
        "headline": snap.get("headline", ""),
        "disclaimers": snap.get(
            "disclaimers",
            ["A trend is not a price forecast.", "National averages can differ from local mandi rates."],
        ),
        "macro": snap.get("macro", {"retail_cpi_yoy_pct": 6.17, "food_cpi_yoy_pct": 9.04}),
        "commodities": commodities,
        "summary": {
            "cost_spikes_count": cost_spikes,
            "margin_squeezed_count": margin_squeezed,
            "buy_early_count": buy_early_count,
            "small_lots_count": small_lots_count,
            "expiry_risk_count": expiry_risk_count,
        },
        "items": watch_items,
        "expiry_alerts": expiry_alerts,
        "recent_cost_updates": [dict(r) for r in hist_rows],
    }
