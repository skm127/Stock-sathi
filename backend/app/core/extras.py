"""Phase 5 core engines: Money Leak Meter, Sales Growth, Events, Stock CRUD, Dues, and Agent."""

from __future__ import annotations

import hashlib
import json
import math
import re
import sqlite3
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from urllib.parse import quote

from app.core.decisions import evaluate_product_decision
from app.core.explainer import generate_verified_explanation
from app.core.festivals import (
    FESTIVAL_PLANNING_DISCLAIMER,
    FESTIVAL_WINDOWS,
    SEASONAL_AND_FESTIVAL_TIMELINE,
    SUPPORTED_STATES,
    event_matches_state,
)
from app.core.ingestion import query_actions, rebuild_daily_and_decisions
from app.db.database import get_active_dataset_id


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _touch_sync_and_auto_alerts(conn: sqlite3.Connection, dataset_id: int) -> None:
    """Stamp auto_sync_at and refresh deduped system notifications when store state changes."""
    conn.execute("UPDATE datasets SET auto_sync_at = ? WHERE id = ?", (_now_iso(), dataset_id))
    run_autonomous_agent_check(conn, dedupe=True)


def compute_money_leak_meter(conn: sqlite3.Connection) -> Optional[Dict[str, Any]]:
    """Aggregate margin at risk, cash stuck in slow/dead stock, and estimated missed sales."""
    actions = query_actions(conn)
    if actions is None:
        return None
    ds_id = actions["dataset_id"]
    items = actions["items"]

    margin_at_risk = round(
        sum(i["margin_at_risk"] for i in items if i["status"] in ("Critical", "Reorder")),
        2,
    )
    cash_in_slow_dead = round(
        sum(i["cash_tied_up"] for i in items if i["status"] in ("Slow", "Dead")),
        2,
    )

    # Estimate missed sales strictly from flagged stockout_run days (labelled as estimate per Rule 5)
    anom_rows = conn.execute(
        """
        SELECT product_id, details_json
        FROM anomalies
        WHERE dataset_id = ? AND anomaly_type = 'stockout_run'
        """,
        (ds_id,),
    ).fetchall()

    price_by_pid = {i["product_id"]: float(i["selling_price"]) for i in items}
    estimated_missed_sales = 0.0
    stockout_sku_count = 0
    seen_pids = set()
    for r in anom_rows:
        pid = r["product_id"]
        details = json.loads(r["details_json"] or "{}")
        zero_days = float(details.get("zero_days") or 0.0)
        prior_avg = float(details.get("prior_daily_avg") or 0.0)
        price = price_by_pid.get(pid, 0.0)
        estimated_missed_sales += zero_days * prior_avg * price
        if pid not in seen_pids:
            seen_pids.add(pid)
            stockout_sku_count += 1

    return {
        "dataset_id": ds_id,
        "margin_at_risk": margin_at_risk,
        "cash_stuck_in_slow": cash_in_slow_dead,
        "estimated_missed_sales": round(estimated_missed_sales, 2),
        "stockout_sku_count": stockout_sku_count,
        "is_estimate": True,
        "label": "Estimated missed sales derived from detected stockout zero-runs and pre-stockout daily sales.",
    }


def compute_sales_summary(
    conn: sqlite3.Connection,
    lang: str = "en",
) -> Optional[Dict[str, Any]]:
    """Compute weekly & monthly sales growth, rising/falling products, and verified summary."""
    ds_id = get_active_dataset_id(conn)
    if ds_id is None:
        return None

    ds = conn.execute("SELECT * FROM datasets WHERE id = ?", (ds_id,)).fetchone()
    if not ds or not ds["has_sales"]:
        return None

    rows = conn.execute(
        """
        SELECT date, SUM(revenue) AS rev, SUM(quantity_sold) AS units
        FROM sales_daily
        WHERE dataset_id = ?
        GROUP BY date
        ORDER BY date ASC
        """,
        (ds_id,),
    ).fetchall()
    if not rows:
        return None

    # Weekly buckets (ISO week Mon-Sun) & Monthly buckets (YYYY-MM)
    weekly_map: Dict[str, Dict[str, float]] = {}
    monthly_map: Dict[str, Dict[str, float]] = {}
    for r in rows:
        d_obj = date.fromisoformat(r["date"])
        iso_y, iso_w, _ = d_obj.isocalendar()
        w_key = f"{iso_y}-W{iso_w:02d}"
        m_key = d_obj.strftime("%Y-%m")
        rev = float(r["rev"] or 0.0)
        units = float(r["units"] or 0.0)

        wb = weekly_map.setdefault(w_key, {"revenue": 0.0, "units": 0.0})
        wb["revenue"] += rev
        wb["units"] += units

        mb = monthly_map.setdefault(m_key, {"revenue": 0.0, "units": 0.0})
        mb["revenue"] += rev
        mb["units"] += units

    weekly_keys = sorted(weekly_map.keys())[-12:]
    weekly_series = [
        {
            "period": k,
            "revenue": round(weekly_map[k]["revenue"], 2),
            "units": round(weekly_map[k]["units"], 1),
        }
        for k in weekly_keys
    ]

    monthly_keys = sorted(monthly_map.keys())[-12:]
    monthly_series = [
        {
            "period": k,
            "revenue": round(monthly_map[k]["revenue"], 2),
            "units": round(monthly_map[k]["units"], 1),
        }
        for k in monthly_keys
    ]

    # Compute WoW & MoM on last two complete/trailing windows
    last_date = date.fromisoformat(ds["last_sales_date"])
    this_7_start = (last_date - timedelta(days=6)).isoformat()
    prev_7_start = (last_date - timedelta(days=13)).isoformat()
    prev_7_end = (last_date - timedelta(days=7)).isoformat()

    this_week_rev = sum(float(r["rev"]) for r in rows if r["date"] >= this_7_start)
    prev_week_rev = sum(float(r["rev"]) for r in rows if prev_7_start <= r["date"] <= prev_7_end)
    wow_pct = round(((this_week_rev - prev_week_rev) / prev_week_rev) * 100.0, 1) if prev_week_rev > 0 else 0.0

    this_30_start = (last_date - timedelta(days=29)).isoformat()
    prev_30_start = (last_date - timedelta(days=59)).isoformat()
    prev_30_end = (last_date - timedelta(days=30)).isoformat()

    this_month_rev = sum(float(r["rev"]) for r in rows if r["date"] >= this_30_start)
    prev_month_rev = sum(float(r["rev"]) for r in rows if prev_30_start <= r["date"] <= prev_30_end)
    mom_pct = round(((this_month_rev - prev_month_rev) / prev_month_rev) * 100.0, 1) if prev_month_rev > 0 else 0.0

    # Rising & falling products from detected trend anomalies
    trend_rows = conn.execute(
        """
        SELECT a.product_id, p.product_name, p.category, a.anomaly_type, a.pct_change
        FROM anomalies a
        JOIN products p ON p.dataset_id = a.dataset_id AND p.product_id = a.product_id
        WHERE a.dataset_id = ? AND a.anomaly_type IN ('trend_up', 'trend_down') AND p.is_archived = 0
        ORDER BY ABS(a.pct_change) DESC
        """,
        (ds_id,),
    ).fetchall()

    rising = [
        {
            "product_id": r["product_id"],
            "product_name": r["product_name"],
            "category": r["category"],
            "pct_change": float(r["pct_change"] or 0.0),
        }
        for r in trend_rows
        if r["anomaly_type"] == "trend_up"
    ]
    falling = [
        {
            "product_id": r["product_id"],
            "product_name": r["product_name"],
            "category": r["category"],
            "pct_change": float(r["pct_change"] or 0.0),
        }
        for r in trend_rows
        if r["anomaly_type"] == "trend_down"
    ]

    facts = {
        "this_week_rev": round(this_week_rev, 0),
        "prev_week_rev": round(prev_week_rev, 0),
        "wow_pct": wow_pct,
        "this_month_rev": round(this_month_rev, 0),
        "prev_month_rev": round(prev_month_rev, 0),
        "mom_pct": mom_pct,
        "rising_count": len(rising),
        "falling_count": len(falling),
    }

    if lang == "hi":
        summary_text = (
            f"पिछले 7 दिन की बिक्री Rs {facts['this_week_rev']:,.0f} रही ({wow_pct:+.1f}% बदलाव)। "
            f"पिछले 30 दिन की बिक्री Rs {facts['this_month_rev']:,.0f} ({mom_pct:+.1f}%) है; "
            f"{len(rising)} सामान बढ़ रहे हैं और {len(falling)} घट रहे हैं।"
        )
    elif lang == "or":
        summary_text = (
            f"ଗତ 7 ଦିନର ବିକ୍ରି Rs {facts['this_week_rev']:,.0f} ({wow_pct:+.1f}%)। "
            f"ଗତ 30 ଦିନର ବିକ୍ରି Rs {facts['this_month_rev']:,.0f} ({mom_pct:+.1f}%) ଅଟେ; "
            f"{len(rising)}ଟି ବଢୁଛି ଏବଂ {len(falling)}ଟି କମୁଛି।"
        )
    else:
        summary_text = (
            f"Last 7-day sales reached Rs {facts['this_week_rev']:,.0f} ({wow_pct:+.1f}% vs prior 7 days), "
            f"and 30-day sales hit Rs {facts['this_month_rev']:,.0f} ({mom_pct:+.1f}%). "
            f"{len(rising)} products are rising (>30%) and {len(falling)} are declining."
        )

    # Attempt optional verified LLM wording only on EN summary (keeps numbers exact)
    summary_source = "template"
    if lang == "en":
        llm_text, llm_src = generate_verified_explanation(
            {
                "product_name": "Overall Shop Sales",
                "product_id": "SHOP",
                "status": "Healthy",
                **facts,
            },
            use_llm=False,  # Deterministic template fast by default; LLM verified path tested separately
        )
        _ = llm_text
        summary_source = llm_src

    # Weekday pattern (Mon..Sun) across the whole shop
    wd_names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    wd_buckets: Dict[int, List[tuple[float, float]]] = {i: [] for i in range(7)}
    for r in rows:
        wd = date.fromisoformat(r["date"]).weekday()
        wd_buckets[wd].append((float(r["rev"] or 0.0), float(r["units"] or 0.0)))

    overall_day_rev = (
        sum(float(r["rev"] or 0.0) for r in rows) / max(1, len(rows))
    )
    weekday_pattern = []
    for wd_idx in range(7):
        pts = wd_buckets[wd_idx]
        avg_r = (sum(p[0] for p in pts) / len(pts)) if pts else 0.0
        avg_u = (sum(p[1] for p in pts) / len(pts)) if pts else 0.0
        idx_pct = round(((avg_r - overall_day_rev) / overall_day_rev) * 100.0, 1) if overall_day_rev > 0 else 0.0
        weekday_pattern.append(
            {
                "day": wd_names[wd_idx],
                "avg_revenue": round(avg_r, 2),
                "avg_units": round(avg_u, 1),
                "vs_avg_pct": idx_pct,
            }
        )

    # Unusual changes digest (spikes, stockout zero-runs, >30% trends)
    unusual_rows = conn.execute(
        """
        SELECT a.product_id, p.product_name, a.date, a.anomaly_type, a.robust_z, a.pct_change, a.details_json
        FROM anomalies a
        JOIN products p ON p.dataset_id = a.dataset_id AND p.product_id = a.product_id
        WHERE a.dataset_id = ? AND p.is_archived = 0 AND a.anomaly_type != 'festival_spike'
        ORDER BY
          CASE a.anomaly_type
            WHEN 'spike' THEN 0
            WHEN 'stockout_run' THEN 1
            ELSE 2
          END,
          a.date DESC
        LIMIT 15
        """,
        (ds_id,),
    ).fetchall()
    unusual_changes = []
    for ur in unusual_rows:
        det = json.loads(ur["details_json"] or "{}")
        atype = ur["anomaly_type"]
        if atype == "spike":
            msg = f"Sudden bulk sale of {int(det.get('observed', 0))} units on {ur['date']} (normal ~{det.get('weekday_expected', 0)}/day); excluded from forecast."
        elif atype == "stockout_run":
            msg = f"{det.get('zero_days', 0)} consecutive zero-sale days starting {ur['date']} (prior avg {det.get('prior_daily_avg', 0)}/day); flagged as stockout."
        elif atype == "trend_up":
            msg = f"Demand jumped {ur['pct_change']:+.1f}% in last 28 days vs previous 28 days."
        else:
            msg = f"Demand dropped {ur['pct_change']:+.1f}% in last 28 days vs previous 28 days."
        unusual_changes.append(
            {
                "product_id": ur["product_id"],
                "product_name": ur["product_name"],
                "date": ur["date"],
                "anomaly_type": atype,
                "message": msg,
            }
        )

    return {
        "dataset_id": ds_id,
        "this_week_rev": round(this_week_rev, 2),
        "wow_pct": wow_pct,
        "this_month_rev": round(this_month_rev, 2),
        "mom_pct": mom_pct,
        "weekly": weekly_series,
        "monthly": monthly_series,
        "weekday_pattern": weekday_pattern,
        "rising_products": rising,
        "falling_products": falling,
        "unusual_changes": unusual_changes,
        "summary_text": summary_text,
        "summary_source": summary_source,
    }


def get_shop_profile(conn: sqlite3.Connection) -> Dict[str, Any]:
    """Return active shop owner profile (name, shop name, state, warehouse & WhatsApp contacts)."""
    row = conn.execute("SELECT * FROM shop_profiles WHERE id = 1").fetchone()
    if not row:
        return {
            "owner_name": "Shop Owner",
            "shop_name": "StockSaathi Kirana Store",
            "state": "Odisha",
            "warehouse_phone": "",
            "owner_whatsapp_phone": "",
            "whatsapp_opt_in": False,
            "bot_language": "en",
            "active_role": "owner",
            "has_password": False,
            "is_configured": False,
            "supported_states": SUPPORTED_STATES,
        }
    row_d = dict(row)
    return {
        "owner_name": row_d["owner_name"],
        "shop_name": row_d["shop_name"],
        "state": row_d["state"],
        "warehouse_phone": row_d["warehouse_phone"],
        "owner_whatsapp_phone": row_d.get("owner_whatsapp_phone") or "",
        "whatsapp_opt_in": bool(row_d.get("whatsapp_opt_in") or 0),
        "bot_language": row_d.get("bot_language") or "en",
        "active_role": row_d["active_role"],
        "has_password": bool(row_d["password_hash"]),
        "is_configured": True,
        "supported_states": SUPPORTED_STATES,
    }


def login_or_update_profile(conn: sqlite3.Connection, payload: Dict[str, Any]) -> Dict[str, Any]:
    """Authenticate/register shop owner with name, shop name, password & state, or switch employee role."""
    role = payload.get("role", "owner")
    now_iso = _now_iso()
    existing_row = conn.execute("SELECT * FROM shop_profiles WHERE id = 1").fetchone()
    existing = dict(existing_row) if existing_row else None

    if role == "employee":
        if existing:
            conn.execute("UPDATE shop_profiles SET active_role = 'employee', updated_at = ? WHERE id = 1", (now_iso,))
            conn.commit()
        prof = get_shop_profile(conn)
        return {
            "role": "employee",
            "display_name": f"Store Employee ({prof['shop_name']})",
            "permissions": ["check_stock", "add_received_stock", "report_shortage"],
            **prof,
        }

    owner_name = (payload.get("owner_name") or "").strip()
    shop_name = (payload.get("shop_name") or "").strip()
    state = (payload.get("state") or "").strip()
    warehouse_phone = (payload.get("warehouse_phone") or "").strip()
    raw_password = payload.get("password") or ""

    # Preserve existing profile values if switching role cleanly without re-typing
    final_owner = owner_name or (existing["owner_name"] if existing else "Shop Owner")
    final_shop = shop_name or (existing["shop_name"] if existing else "StockSaathi Kirana Store")
    final_state = state or (existing["state"] if existing else "Odisha")
    final_phone = (
        warehouse_phone
        if payload.get("warehouse_phone") is not None
        else (existing["warehouse_phone"] if existing else "")
    )
    final_owner_wa = (
        (payload.get("owner_whatsapp_phone") or "").strip()
        if payload.get("owner_whatsapp_phone") is not None
        else (existing.get("owner_whatsapp_phone", "") if existing else "")
    )
    final_opt_in = (
        1
        if payload.get("whatsapp_opt_in")
        else (
            0
            if payload.get("whatsapp_opt_in") is False
            else int(existing.get("whatsapp_opt_in", 0) if existing else 0)
        )
    )
    final_bot_lang = (
        payload.get("bot_language")
        if payload.get("bot_language") in ("en", "hi", "or")
        else (existing.get("bot_language", "en") if existing else "en")
    )

    pw_hash = existing["password_hash"] if existing else ""
    if raw_password and payload.get("verify_existing") and pw_hash:
        attempted = hashlib.sha256(raw_password.encode("utf-8")).hexdigest()
        if attempted != pw_hash:
            raise ValueError("Incorrect password for this shop profile.")
    elif raw_password:
        pw_hash = hashlib.sha256(raw_password.encode("utf-8")).hexdigest()

    prev_state = existing["state"] if existing else "Odisha"
    conn.execute(
        """
        INSERT INTO shop_profiles (
            id, owner_name, shop_name, state, warehouse_phone,
            owner_whatsapp_phone, whatsapp_opt_in, bot_language,
            password_hash, active_role, updated_at
        ) VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, 'owner', ?)
        ON CONFLICT(id) DO UPDATE SET
            owner_name = excluded.owner_name,
            shop_name = excluded.shop_name,
            state = excluded.state,
            warehouse_phone = excluded.warehouse_phone,
            owner_whatsapp_phone = excluded.owner_whatsapp_phone,
            whatsapp_opt_in = excluded.whatsapp_opt_in,
            bot_language = excluded.bot_language,
            password_hash = CASE WHEN excluded.password_hash != '' THEN excluded.password_hash ELSE shop_profiles.password_hash END,
            active_role = 'owner',
            updated_at = excluded.updated_at
        """,
        (
            final_owner,
            final_shop,
            final_state,
            final_phone,
            final_owner_wa,
            final_opt_in,
            final_bot_lang,
            pw_hash,
            now_iso,
        ),
    )

    ds_id = get_active_dataset_id(conn)
    if ds_id is not None and (final_state != prev_state or owner_name or shop_name):
        _touch_sync_and_auto_alerts(conn, ds_id)

    conn.commit()
    prof = get_shop_profile(conn)
    return {
        "role": "owner",
        "display_name": f"{prof['owner_name']} · {prof['shop_name']}",
        "permissions": ["all"],
        **prof,
    }


def compute_festive_timeline(conn: sqlite3.Connection) -> Optional[Dict[str, Any]]:
    """Compute state-aware upcoming festival/seasonal timeline with historical uplifts and stocks needed."""
    actions = query_actions(conn)
    if actions is None:
        return None

    prof = get_shop_profile(conn)
    owner_state = prof["state"]

    ds_id = actions["dataset_id"]
    ref_date = (
        date.fromisoformat(actions["last_sales_date"])
        if actions["last_sales_date"]
        else date.today()
    )
    items = [
        i
        for i in actions["items"]
        if i["forecast_allowed"] and i["status"] not in ("Dead", "Insufficient Data")
    ]

    # Preload daily sales for historical festival uplift calculation
    daily_rows = conn.execute(
        "SELECT product_id, date, quantity_sold FROM sales_daily WHERE dataset_id = ?",
        (ds_id,),
    ).fetchall()
    by_prod_date: Dict[str, Dict[date, float]] = {}
    for r in daily_rows:
        by_prod_date.setdefault(r["product_id"], {})[date.fromisoformat(r["date"])] = float(
            r["quantity_sold"]
        )

    def _sku_historical_uplift(pid: str, past_windows: List[tuple[date, date]]) -> Optional[float]:
        dmap = by_prod_date.get(pid, {})
        if not dmap or not past_windows:
            return None
        ratios: List[float] = []
        for pw_start, pw_end in past_windows:
            if pw_end >= ref_date:
                continue
            fest_days = [
                pw_start + timedelta(days=k)
                for k in range((pw_end - pw_start).days + 1)
            ]
            # Restrict to days within dataset range
            fest_vals = [dmap.get(d, 0.0) for d in fest_days]
            base_days = [pw_start - timedelta(days=k) for k in range(1, 29)]
            base_vals = [dmap.get(d, 0.0) for d in base_days if d in dmap]
            if len(base_vals) < 10:
                continue
            base_avg = sum(dmap.get(d, 0.0) for d in base_days) / 28.0
            fest_avg = sum(fest_vals) / max(1, len(fest_vals))
            if base_avg > 0.2:
                pct = ((fest_avg - base_avg) / base_avg) * 100.0
                if pct > 5.0:
                    ratios.append(min(250.0, pct))
        if ratios:
            return round(sum(ratios) / len(ratios), 1)
        return None

    timeline_entries: List[Dict[str, Any]] = []

    # 1. Built-in upcoming festivals & seasonal peaks filtered for owner's state
    for entry in SEASONAL_AND_FESTIVAL_TIMELINE:
        if not event_matches_state(entry, owner_state):
            continue
        windows: List[tuple[date, date]] = list(entry["windows"])  # type: ignore[arg-type]
        upcoming = [w for w in windows if w[1] >= ref_date]
        if not upcoming:
            continue
        start_d, end_d = sorted(upcoming, key=lambda w: w[0])[0]
        past_wins = [w for w in windows if w[1] < ref_date]

        prep_days = min(21 if entry["kind"] == "season" else 14, (end_d - max(start_d, ref_date)).days + 1)
        prep_days = max(3, prep_days)
        days_until = max(0, (start_d - ref_date).days)
        is_active = start_d <= ref_date <= end_d

        cat_set = set(entry["categories"])  # type: ignore[arg-type]
        default_up = float(entry["default_uplift_pct"])  # type: ignore[arg-type]

        stocks_needed: List[Dict[str, Any]] = []
        hist_hits = 0

        for it in items:
            pid = it["product_id"]
            if it.get("days_to_expiry") is not None and it["days_to_expiry"] <= 21:
                continue  # Never recommend festival bulk buying on batch expiring soon
            if (
                it.get("shelf_life_days") is not None
                and it.get("days_of_cover") is not None
                and float(it["days_of_cover"]) > float(it["shelf_life_days"])
            ):
                continue
            d = float(it["daily_demand"] or 0.0)
            if d <= 0.05:
                continue
            in_cat = it["category"] in cat_set
            hist_up = _sku_historical_uplift(pid, past_wins) if (in_cat or entry["kind"] == "festival") else None
            if hist_up is not None:
                sku_uplift = hist_up
                src = "historical"
                hist_hits += 1
            elif in_cat:
                sku_uplift = default_up
                src = "category_estimate"
            else:
                continue  # Keep festival prep focused on relevant categories & lifted items

            expected_fest_units = round(d * (1.0 + sku_uplift / 100.0) * prep_days, 1)
            pack = max(1, int(it["pack_size"] or 1))
            lt = max(1, int(it["lead_time_days"] or 7))
            cur_stock = it["current_stock"]
            on_order = int(it["on_order_qty"] or 0)

            if cur_stock is None or it["stock_advice_disabled"]:
                raw_extra = expected_fest_units
            else:
                projected_on_hand_at_start = max(0.0, float(cur_stock) - d * days_until)
                raw_extra = max(0.0, expected_fest_units - projected_on_hand_at_start - on_order)

            extra_units = int(math.ceil(raw_extra / pack) * pack) if raw_extra > 0 else 0
            extra_boxes = extra_units // pack
            est_cost = round(extra_units * float(it["unit_cost"] or 0.0), 2)
            order_by = max(ref_date, start_d - timedelta(days=lt)).isoformat()

            stocks_needed.append(
                {
                    "product_id": pid,
                    "product_name": it["product_name"],
                    "category": it["category"],
                    "current_stock": cur_stock,
                    "expected_fest_units": expected_fest_units,
                    "extra_units_to_order": extra_units,
                    "extra_boxes_to_order": extra_boxes,
                    "pack_size": pack,
                    "order_by_date": order_by,
                    "estimated_cost": est_cost,
                    "uplift_pct": sku_uplift,
                    "source": src,
                }
            )

        stocks_needed.sort(
            key=lambda x: (-x["extra_units_to_order"], -x["expected_fest_units"])
        )
        top_stocks = stocks_needed[:10]
        avg_uplift = (
            round(sum(s["uplift_pct"] for s in top_stocks) / len(top_stocks), 1)
            if top_stocks
            else default_up
        )
        earliest_order = (
            min(s["order_by_date"] for s in top_stocks)
            if top_stocks
            else max(ref_date, start_d - timedelta(days=5)).isoformat()
        )
        explicit_ob = entry.get("explicit_order_by")
        if isinstance(explicit_ob, date):
            eff_ob = max(ref_date, explicit_ob).isoformat()
            earliest_order = min(earliest_order, eff_ob) if top_stocks else eff_ob

        timeline_entries.append(
            {
                "id": f"cal-{entry['name'].lower().replace(' ', '-')}",
                "name": str(entry["name"]),
                "kind": str(entry["kind"]),
                "date_label": str(entry.get("date_label") or start_d.isoformat()),
                "start_date": start_d.isoformat(),
                "end_date": end_d.isoformat(),
                "days_until": days_until,
                "is_active_now": is_active,
                "prep_window_days": prep_days,
                "order_by_date": earliest_order,
                "uplift_pct": avg_uplift,
                "uplift_source": "historical" if hist_hits >= 2 else "category_estimate",
                "prep_note": str(entry["prep_note"]),
                "total_extra_units": sum(s["extra_units_to_order"] for s in top_stocks),
                "total_extra_boxes": sum(s["extra_boxes_to_order"] for s in top_stocks),
                "total_extra_cost": round(sum(s["estimated_cost"] for s in top_stocks), 2),
                "stocks_needed": top_stocks,
            }
        )

    # 2. Include owner-added custom events from events table
    custom_events = list_events(conn)
    for ev in custom_events:
        start_d = date.fromisoformat(ev["start_date"])
        end_d = date.fromisoformat(ev["end_date"])
        if end_d < ref_date:
            continue
        days_until = max(0, (start_d - ref_date).days)
        prep_days = max(1, min(21, (end_d - max(start_d, ref_date)).days + 1))
        up_pct = float(ev["uplift_pct"])
        top_custom: List[Dict[str, Any]] = []
        for it in sorted(items, key=lambda x: -(x["daily_demand"] or 0.0))[:8]:
            d = float(it["daily_demand"] or 0.0)
            if d <= 0.05:
                continue
            exp_u = round(d * (1.0 + up_pct / 100.0) * prep_days, 1)
            pack = max(1, int(it["pack_size"] or 1))
            lt = max(1, int(it["lead_time_days"] or 7))
            cur_stock = it["current_stock"]
            raw_extra = (
                exp_u
                if (cur_stock is None or it["stock_advice_disabled"])
                else max(0.0, exp_u - max(0.0, float(cur_stock) - d * days_until) - int(it["on_order_qty"] or 0))
            )
            extra_u = int(math.ceil(raw_extra / pack) * pack) if raw_extra > 0 else 0
            top_custom.append(
                {
                    "product_id": it["product_id"],
                    "product_name": it["product_name"],
                    "category": it["category"],
                    "current_stock": cur_stock,
                    "expected_fest_units": exp_u,
                    "extra_units_to_order": extra_u,
                    "extra_boxes_to_order": extra_u // pack,
                    "pack_size": pack,
                    "order_by_date": max(ref_date, start_d - timedelta(days=lt)).isoformat(),
                    "estimated_cost": round(extra_u * float(it["unit_cost"] or 0.0), 2),
                    "uplift_pct": up_pct,
                    "source": ev["source"],
                }
            )
        timeline_entries.append(
            {
                "id": f"custom-{ev['id']}",
                "name": ev["name"],
                "kind": "custom_event",
                "date_label": f"{ev['start_date']}..{ev['end_date']}",
                "start_date": ev["start_date"],
                "end_date": ev["end_date"],
                "days_until": days_until,
                "is_active_now": start_d <= ref_date <= end_d,
                "prep_window_days": prep_days,
                "order_by_date": min((s["order_by_date"] for s in top_custom), default=ref_date.isoformat()),
                "uplift_pct": up_pct,
                "uplift_source": ev["source"],
                "prep_note": "Owner-scheduled local festival or wedding week.",
                "total_extra_units": sum(s["extra_units_to_order"] for s in top_custom),
                "total_extra_boxes": sum(s["extra_boxes_to_order"] for s in top_custom),
                "total_extra_cost": round(sum(s["estimated_cost"] for s in top_custom), 2),
                "stocks_needed": top_custom,
            }
        )

    timeline_entries.sort(key=lambda e: (not e["is_active_now"], e["days_until"], e["start_date"]))

    return {
        "dataset_id": ds_id,
        "state": owner_state,
        "reference_date": ref_date.isoformat(),
        "planning_disclaimer": FESTIVAL_PLANNING_DISCLAIMER,
        "events": timeline_entries,
    }


def estimate_festival_uplift(
    conn: sqlite3.Connection,
    dataset_id: int,
    event_name: str,
    owner_uplift_pct: float,
) -> tuple[float, str]:
    """Compute historical festival uplift from past sales if matching window exists, else owner estimate."""
    norm_name = event_name.strip().lower()
    matching_windows = [
        (start, end)
        for fname, start, end in FESTIVAL_WINDOWS
        if fname.lower() in norm_name or norm_name in fname.lower()
    ]
    if not matching_windows:
        return round(float(owner_uplift_pct), 1), "owner_estimate"

    # Check if dataset has historical sales inside any matching window and surrounding 28 days
    fest_ratios: List[float] = []
    for start, end in matching_windows:
        fest_row = conn.execute(
            """
            SELECT AVG(day_units) AS avg_u, COUNT(*) AS n_days
            FROM (
                SELECT date, SUM(quantity_sold) AS day_units
                FROM sales_daily
                WHERE dataset_id = ? AND date >= ? AND date <= ?
                GROUP BY date
            )
            """,
            (dataset_id, start.isoformat(), end.isoformat()),
        ).fetchone()
        if not fest_row or int(fest_row["n_days"] or 0) < 2 or fest_row["avg_u"] is None:
            continue

        base_start = (start - timedelta(days=28)).isoformat()
        base_end = (start - timedelta(days=1)).isoformat()
        base_row = conn.execute(
            """
            SELECT AVG(day_units) AS avg_u, COUNT(*) AS n_days
            FROM (
                SELECT date, SUM(quantity_sold) AS day_units
                FROM sales_daily
                WHERE dataset_id = ? AND date >= ? AND date <= ?
                GROUP BY date
            )
            """,
            (dataset_id, base_start, base_end),
        ).fetchone()
        if base_row and int(base_row["n_days"] or 0) >= 14 and (base_row["avg_u"] or 0) > 0:
            ratio = (float(fest_row["avg_u"]) - float(base_row["avg_u"])) / float(base_row["avg_u"])
            fest_ratios.append(ratio * 100.0)

    if fest_ratios:
        avg_uplift = max(0.0, round(sum(fest_ratios) / len(fest_ratios), 1))
        return avg_uplift, "historical"

    return round(float(owner_uplift_pct), 1), "owner_estimate"


def create_event(
    conn: sqlite3.Connection,
    *,
    name: str,
    start_date: str,
    end_date: str,
    uplift_pct: float,
) -> Optional[Dict[str, Any]]:
    ds_id = get_active_dataset_id(conn)
    if ds_id is None:
        return None
    resolved_uplift, source = estimate_festival_uplift(conn, ds_id, name, uplift_pct)
    cur = conn.execute(
        """
        INSERT INTO events (dataset_id, name, start_date, end_date, uplift_pct, source)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (ds_id, name.strip(), start_date, end_date, resolved_uplift, source),
    )
    event_id = int(cur.lastrowid)
    # Recompute decisions cleanly with event uplift factored into forecast
    rebuild_daily_and_decisions(conn, ds_id)
    _touch_sync_and_auto_alerts(conn, ds_id)
    conn.commit()
    row = conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
    return dict(row) if row else None


def list_events(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
    ds_id = get_active_dataset_id(conn)
    if ds_id is None:
        return []
    rows = conn.execute(
        "SELECT * FROM events WHERE dataset_id = ? ORDER BY start_date ASC",
        (ds_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def delete_event(conn: sqlite3.Connection, event_id: int) -> bool:
    ds_id = get_active_dataset_id(conn)
    if ds_id is None:
        return False
    cur = conn.execute("DELETE FROM events WHERE id = ? AND dataset_id = ?", (event_id, ds_id))
    if cur.rowcount == 0:
        return False
    rebuild_daily_and_decisions(conn, ds_id)
    _touch_sync_and_auto_alerts(conn, ds_id)
    conn.commit()
    return True


def _recompute_single_product_decision(conn: sqlite3.Connection, dataset_id: int, product_id: str) -> None:
    """Re-evaluate decision metrics for one SKU after a stock edit without rerunning ML."""
    ds = conn.execute("SELECT has_inventory, last_sales_date FROM datasets WHERE id = ?", (dataset_id,)).fetchone()
    prod = conn.execute(
        "SELECT * FROM products WHERE dataset_id = ? AND product_id = ?",
        (dataset_id, product_id),
    ).fetchone()
    if not ds or not prod:
        return
    inv = conn.execute(
        "SELECT * FROM inventory WHERE dataset_id = ? AND product_id = ?",
        (dataset_id, product_id),
    ).fetchone()
    fc = conn.execute(
        "SELECT * FROM forecasts WHERE dataset_id = ? AND product_id = ? AND horizon_days = 30",
        (dataset_id, product_id),
    ).fetchone()
    pd_old = conn.execute(
        "SELECT days_since_last_sale FROM product_decisions WHERE dataset_id = ? AND product_id = ?",
        (dataset_id, product_id),
    ).fetchone()
    price_row = conn.execute(
        """
        SELECT avg_selling_price FROM sales_daily
        WHERE dataset_id = ? AND product_id = ?
        ORDER BY date DESC LIMIT 1
        """,
        (dataset_id, product_id),
    ).fetchone()

    ref_date = date.fromisoformat(ds["last_sales_date"]) if ds["last_sales_date"] else date.today()
    selling_price = float(price_row["avg_selling_price"]) if price_row else (float(inv["unit_cost"]) * 1.2 if inv else 0.0)
    days_since_last = int(pd_old["days_since_last_sale"]) if pd_old and pd_old["days_since_last_sale"] is not None else 999

    dec = evaluate_product_decision(
        product_id=product_id,
        product_name=prod["product_name"],
        reference_date=ref_date,
        daily_demand=fc["daily_demand"] if fc else None,
        daily_error=fc["daily_error"] if fc else None,
        forecast_allowed=bool(fc["forecast_allowed"]) if fc else False,
        confidence=fc["confidence"] if fc else "none",
        insufficient_reason=fc["insufficient_reason"] if fc else "New product added manually; awaiting 14 days of sales.",
        days_since_last_sale=days_since_last,
        selling_price=selling_price,
        pack_size=int(prod["pack_size"] or 1),
        has_inventory_data=bool(ds["has_inventory"]) and (inv is not None),
        current_stock=inv["current_stock"] if inv else None,
        reorder_level=float(inv["reorder_level"]) if inv else 0.0,
        unit_cost=float(inv["unit_cost"]) if inv else 0.0,
        lead_time_days=int(inv["lead_time_days"]) if inv else 7,
        lead_time_assumed=bool(inv["lead_time_assumed"]) if inv else False,
        on_order_qty=int(inv["on_order_qty"]) if inv else 0,
        is_unknown_product=bool(prod["is_unknown_placeholder"]),
        shelf_life_days=int(prod["shelf_life_days"]) if prod["shelf_life_days"] is not None else None,
        expiry_date=inv["expiry_date"] if inv else None,
    )
    conn.execute(
        """
        INSERT INTO product_decisions (
            dataset_id, product_id, status, days_of_cover, reorder_point,
            raw_order_qty, recommended_order_qty, order_cost, order_by_date,
            margin_per_unit, margin_at_risk, cash_tied_up, days_since_last_sale,
            stock_advice_disabled, facts_json, explanation_text, explanation_source
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'template')
        ON CONFLICT(dataset_id, product_id) DO UPDATE SET
            status = excluded.status,
            days_of_cover = excluded.days_of_cover,
            reorder_point = excluded.reorder_point,
            raw_order_qty = excluded.raw_order_qty,
            recommended_order_qty = excluded.recommended_order_qty,
            order_cost = excluded.order_cost,
            order_by_date = excluded.order_by_date,
            margin_per_unit = excluded.margin_per_unit,
            margin_at_risk = excluded.margin_at_risk,
            cash_tied_up = excluded.cash_tied_up,
            stock_advice_disabled = excluded.stock_advice_disabled,
            facts_json = excluded.facts_json,
            explanation_text = excluded.explanation_text,
            explanation_source = 'template'
        """,
        (
            dataset_id,
            product_id,
            dec.status,
            dec.days_of_cover,
            dec.reorder_point,
            dec.raw_order_qty,
            dec.recommended_order_qty,
            dec.order_cost,
            dec.order_by_date,
            dec.margin_per_unit,
            dec.margin_at_risk,
            dec.cash_tied_up,
            dec.days_since_last_sale,
            int(dec.stock_advice_disabled),
            json.dumps(dec.facts),
            dec.explanation_text,
        ),
    )


def upsert_stock_item(conn: sqlite3.Connection, payload: Dict[str, Any]) -> Dict[str, Any]:
    """Add a new product or resolve an unknown placeholder while preserving history."""
    now_iso = _now_iso()
    ds_id = get_active_dataset_id(conn)
    if ds_id is None:
        cur = conn.execute(
            "INSERT INTO datasets (name, created_at, has_sales, has_inventory, has_products, last_sales_date, is_active) VALUES (?, ?, 0, 1, 1, ?, 1)",
            ("Manual Shop Catalog", now_iso, date.today().isoformat()),
        )
        ds_id = int(cur.lastrowid)
    else:
        conn.execute("UPDATE datasets SET has_inventory = 1, has_products = 1 WHERE id = ?", (ds_id,))

    pid = payload["product_id"].strip()
    conn.execute(
        """
        INSERT INTO products (
            dataset_id, product_id, product_name, category, pack_size,
            shelf_life_days, launch_date, is_unknown_placeholder, is_archived, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, 0, 0, ?, ?)
        ON CONFLICT(dataset_id, product_id) DO UPDATE SET
            product_name = excluded.product_name,
            category = excluded.category,
            pack_size = excluded.pack_size,
            is_unknown_placeholder = 0,
            is_archived = 0,
            updated_at = excluded.updated_at
        """,
        (
            ds_id,
            pid,
            payload["product_name"].strip(),
            payload["category"].strip(),
            max(1, int(payload.get("pack_size", 1))),
            payload.get("shelf_life_days"),
            payload.get("launch_date") or date.today().isoformat(),
            now_iso,
            now_iso,
        ),
    )

    cur_stock = float(payload.get("current_stock", 0.0))
    unit_cost_val = float(payload.get("unit_cost", 0.0))
    mrp_val = float(payload["mrp"]) if payload.get("mrp") is not None else None
    exp_val = payload.get("expiry_date") or None
    conn.execute(
        """
        INSERT INTO inventory (
            dataset_id, product_id, current_stock, reorder_level, unit_cost,
            lead_time_days, lead_time_assumed, stock_is_negative, on_order_qty, mrp, expiry_date, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?, ?)
        ON CONFLICT(dataset_id, product_id) DO UPDATE SET
            current_stock = excluded.current_stock,
            reorder_level = excluded.reorder_level,
            prev_unit_cost = CASE
                WHEN inventory.unit_cost IS NOT NULL AND ABS(inventory.unit_cost - excluded.unit_cost) > 0.0001
                THEN inventory.unit_cost
                ELSE inventory.prev_unit_cost
            END,
            unit_cost = excluded.unit_cost,
            lead_time_days = excluded.lead_time_days,
            lead_time_assumed = 0,
            stock_is_negative = excluded.stock_is_negative,
            on_order_qty = excluded.on_order_qty,
            mrp = COALESCE(excluded.mrp, inventory.mrp),
            expiry_date = COALESCE(excluded.expiry_date, inventory.expiry_date),
            updated_at = excluded.updated_at
        """,
        (
            ds_id,
            pid,
            cur_stock,
            float(payload.get("reorder_level", 0.0)),
            unit_cost_val,
            max(1, int(payload.get("lead_time_days", 7))),
            int(cur_stock < 0),
            max(0, int(payload.get("on_order_qty", 0))),
            mrp_val,
            exp_val,
            now_iso,
        ),
    )

    # Ensure forecast record exists for newly created SKU
    conn.execute(
        """
        INSERT OR IGNORE INTO forecasts (
            dataset_id, product_id, horizon_days, winning_model, confidence,
            forecast_allowed, insufficient_reason, history_days, computed_at
        ) VALUES (?, ?, 30, 'none', 'none', 0, 'Newly added product; minimum 14 days of sales needed.', 0, ?)
        """,
        (ds_id, pid, now_iso),
    )

    _recompute_single_product_decision(conn, ds_id, pid)
    _touch_sync_and_auto_alerts(conn, ds_id)
    conn.commit()
    return {"product_id": pid, "status": "saved"}


def update_stock_item(conn: sqlite3.Connection, product_id: str, patch: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Edit stock levels, receive incoming stock, or update reorder parameters."""
    ds_id = get_active_dataset_id(conn)
    if ds_id is None:
        return None
    prod = conn.execute(
        "SELECT * FROM products WHERE dataset_id = ? AND product_id = ?",
        (ds_id, product_id),
    ).fetchone()
    if not prod:
        return None

    now_iso = _now_iso()
    inv = conn.execute(
        "SELECT * FROM inventory WHERE dataset_id = ? AND product_id = ?",
        (ds_id, product_id),
    ).fetchone()

    cur_stock = float(inv["current_stock"]) if inv and inv["current_stock"] is not None else 0.0
    if patch.get("add_received_qty") is not None:
        cur_stock += float(patch["add_received_qty"])
    elif patch.get("current_stock") is not None:
        cur_stock = float(patch["current_stock"])

    reorder_level = (
        float(patch["reorder_level"])
        if patch.get("reorder_level") is not None
        else (float(inv["reorder_level"]) if inv else 0.0)
    )
    old_cost = float(inv["unit_cost"]) if inv and inv["unit_cost"] is not None else None
    unit_cost = (
        float(patch["unit_cost"])
        if patch.get("unit_cost") is not None
        else (old_cost if old_cost is not None else 0.0)
    )
    existing_prev = float(inv["prev_unit_cost"]) if inv and inv["prev_unit_cost"] is not None else None
    prev_unit_cost = (
        old_cost
        if patch.get("unit_cost") is not None and old_cost is not None and abs(unit_cost - old_cost) > 1e-4
        else existing_prev
    )
    mrp_val = (
        float(patch["mrp"])
        if patch.get("mrp") is not None
        else (float(inv["mrp"]) if inv and inv["mrp"] is not None else None)
    )
    exp_val = (
        patch["expiry_date"]
        if "expiry_date" in patch and patch["expiry_date"] is not None
        else (inv["expiry_date"] if inv else None)
    )
    lead_time = (
        max(1, int(patch["lead_time_days"]))
        if patch.get("lead_time_days") is not None
        else (int(inv["lead_time_days"]) if inv else 7)
    )
    on_order = (
        max(0, int(patch["on_order_qty"]))
        if patch.get("on_order_qty") is not None
        else (int(inv["on_order_qty"]) if inv else 0)
    )

    if patch.get("pack_size") is not None or patch.get("product_name") is not None or patch.get("category") is not None:
        conn.execute(
            """
            UPDATE products SET
                product_name = COALESCE(?, product_name),
                category = COALESCE(?, category),
                pack_size = COALESCE(?, pack_size),
                is_unknown_placeholder = 0,
                updated_at = ?
            WHERE dataset_id = ? AND product_id = ?
            """,
            (
                patch.get("product_name"),
                patch.get("category"),
                patch.get("pack_size"),
                now_iso,
                ds_id,
                product_id,
            ),
        )

    conn.execute("UPDATE datasets SET has_inventory = 1 WHERE id = ?", (ds_id,))
    conn.execute(
        """
        INSERT INTO inventory (
            dataset_id, product_id, current_stock, reorder_level, unit_cost,
            lead_time_days, lead_time_assumed, stock_is_negative, on_order_qty,
            mrp, prev_unit_cost, expiry_date, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(dataset_id, product_id) DO UPDATE SET
            current_stock = excluded.current_stock,
            reorder_level = excluded.reorder_level,
            unit_cost = excluded.unit_cost,
            lead_time_days = excluded.lead_time_days,
            lead_time_assumed = 0,
            stock_is_negative = excluded.stock_is_negative,
            on_order_qty = excluded.on_order_qty,
            mrp = excluded.mrp,
            prev_unit_cost = excluded.prev_unit_cost,
            expiry_date = excluded.expiry_date,
            updated_at = excluded.updated_at
        """,
        (
            ds_id,
            product_id,
            cur_stock,
            reorder_level,
            unit_cost,
            lead_time,
            int(cur_stock < 0),
            on_order,
            mrp_val,
            prev_unit_cost,
            exp_val,
            now_iso,
        ),
    )

    if patch.get("unit_cost") is not None and old_cost is not None and abs(unit_cost - old_cost) > 1e-4:
        conn.execute(
            """
            INSERT INTO price_history (dataset_id, product_id, old_cost, new_cost, mrp, recorded_at, source)
            VALUES (?, ?, ?, ?, ?, ?, 'supplier_bill_update')
            """,
            (ds_id, product_id, old_cost, unit_cost, mrp_val, now_iso),
        )

    _recompute_single_product_decision(conn, ds_id, product_id)
    _touch_sync_and_auto_alerts(conn, ds_id)
    conn.commit()
    return {"product_id": product_id, "current_stock": cur_stock, "status": "updated"}


def archive_stock_item(conn: sqlite3.Connection, product_id: str) -> bool:
    """Soft-archive a product while keeping historical sales_raw & sales_daily intact."""
    ds_id = get_active_dataset_id(conn)
    if ds_id is None:
        return False
    cur = conn.execute(
        "UPDATE products SET is_archived = 1, updated_at = ? WHERE dataset_id = ? AND product_id = ?",
        (_now_iso(), ds_id, product_id),
    )
    if cur.rowcount > 0:
        _touch_sync_and_auto_alerts(conn, ds_id)
    conn.commit()
    return cur.rowcount > 0


def list_dues(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
    ds_id = get_active_dataset_id(conn)
    if ds_id is None:
        return []
    rows = conn.execute(
        "SELECT * FROM dues WHERE dataset_id = ? ORDER BY is_settled ASC, due_date ASC, id DESC",
        (ds_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def create_due(conn: sqlite3.Connection, payload: Dict[str, Any]) -> Dict[str, Any]:
    now_iso = _now_iso()
    ds_id = get_active_dataset_id(conn)
    if ds_id is None:
        cur = conn.execute(
            "INSERT INTO datasets (name, created_at, is_active) VALUES ('Shop Ledger', ?, 1)",
            (now_iso,),
        )
        ds_id = int(cur.lastrowid)
    cur = conn.execute(
        """
        INSERT INTO dues (dataset_id, party_name, direction, amount, due_date, is_settled, notes)
        VALUES (?, ?, ?, ?, ?, 0, ?)
        """,
        (
            ds_id,
            payload["party_name"].strip(),
            payload["direction"],
            round(float(payload["amount"]), 2),
            payload["due_date"],
            payload.get("notes", ""),
        ),
    )
    _touch_sync_and_auto_alerts(conn, ds_id)
    conn.commit()
    row = conn.execute("SELECT * FROM dues WHERE id = ?", (int(cur.lastrowid),)).fetchone()
    return dict(row)


def toggle_due_settled(conn: sqlite3.Connection, due_id: int, is_settled: bool) -> Optional[Dict[str, Any]]:
    cur = conn.execute("UPDATE dues SET is_settled = ? WHERE id = ?", (int(is_settled), due_id))
    if cur.rowcount == 0:
        return None
    row = conn.execute("SELECT * FROM dues WHERE id = ?", (due_id,)).fetchone()
    if row:
        _touch_sync_and_auto_alerts(conn, int(row["dataset_id"]))
    conn.commit()
    return dict(row) if row else None


def create_shortage_notification(conn: sqlite3.Connection, product_id: str, note: str = "") -> Optional[Dict[str, Any]]:
    ds_id = get_active_dataset_id(conn)
    if ds_id is None:
        return None
    prod = conn.execute(
        "SELECT product_name FROM products WHERE dataset_id = ? AND product_id = ?",
        (ds_id, product_id),
    ).fetchone()
    if not prod:
        return None
    now_iso = _now_iso()
    title = f"Floor Shortage Reported: {prod['product_name']}"
    body = note.strip() or f"Employee reported low/empty shelf stock for {prod['product_name']} ({product_id})."
    cur = conn.execute(
        """
        INSERT INTO notifications (dataset_id, severity, title, body, payload_json, created_at, is_read)
        VALUES (?, 'critical', ?, ?, ?, ?, 0)
        """,
        (ds_id, title, body, json.dumps({"product_id": product_id, "type": "shortage_report"}), now_iso),
    )
    conn.execute("UPDATE datasets SET auto_sync_at = ? WHERE id = ?", (now_iso, ds_id))
    conn.commit()
    row = conn.execute("SELECT * FROM notifications WHERE id = ?", (int(cur.lastrowid),)).fetchone()
    return dict(row) if row else None


def run_autonomous_agent_check(conn: sqlite3.Connection, dedupe: bool = False) -> Dict[str, Any]:
    """Run StockSaathi daily check: drafts alerts, festival deadlines, price/expiry risks without EVER ordering."""
    actions = query_actions(conn)
    now_iso = _now_iso()
    if actions is None:
        return {"alerts_created": 0, "notifications": []}

    ds_id = actions["dataset_id"]
    items = actions["items"]
    critical = [i for i in items if i["status"] == "Critical"]
    reorder = [i for i in items if i["status"] == "Reorder"]
    draft_items = critical + reorder
    draft_cost = round(sum(i["order_cost"] for i in draft_items), 2)

    if dedupe:
        # Remove previous auto-generated system cards so background auto-sync stays clutter-free
        conn.execute(
            """
            DELETE FROM notifications
            WHERE dataset_id = ?
              AND json_extract(payload_json, '$.type') IN (
                  'draft_purchase_list', 'dues_check', 'festival_deadline', 'price_watch', 'expiry_alert'
              )
            """,
            (ds_id,),
        )

    created = []
    # 1. Draft Purchase List Notification (owner approval required; never auto-sends)
    if draft_items:
        title = f"Draft Purchase List Ready: {len(critical)} Critical, {len(reorder)} Reorder"
        body = (
            f"Prepared draft purchase order for {len(draft_items)} SKUs totaling Rs {draft_cost:,.0f}. "
            "Review and approve in Money Planner before sending to suppliers."
        )
        payload = {
            "type": "draft_purchase_list",
            "auto_ordered": False,
            "total_cost": draft_cost,
            "items": [
                {
                    "product_id": i["product_id"],
                    "product_name": i["product_name"],
                    "qty": i["recommended_order_qty"],
                    "cost": i["order_cost"],
                }
                for i in draft_items[:15]
            ],
        }
        cur = conn.execute(
            """
            INSERT INTO notifications (dataset_id, severity, title, body, payload_json, created_at, is_read)
            VALUES (?, ?, ?, ?, ?, ?, 0)
            """,
            (ds_id, "critical" if critical else "warning", title, body, json.dumps(payload), now_iso),
        )
        created.append(int(cur.lastrowid))

    # 2. Check Imminent Festival Prep Window
    fest = compute_festive_timeline(conn)
    if fest and fest["events"]:
        nxt = fest["events"][0]
        if nxt["is_active_now"] or nxt["days_until"] <= 35:
            ftitle = f"Festival Prep Alert: {nxt['name']} (Order by {nxt['order_by_date']})"
            fbody = (
                f"{nxt['total_extra_boxes']} extra boxes (est. Rs {nxt['total_extra_cost']:,.0f}) recommended "
                f"for {nxt['name']} (+{nxt['uplift_pct']}% {nxt['uplift_source']})."
            )
            cur = conn.execute(
                """
                INSERT INTO notifications (dataset_id, severity, title, body, payload_json, created_at, is_read)
                VALUES (?, 'warning', ?, ?, ?, ?, 0)
                """,
                (
                    ds_id,
                    ftitle,
                    fbody,
                    json.dumps({"type": "festival_deadline", "event_name": nxt["name"], "order_by": nxt["order_by_date"]}),
                    now_iso,
                ),
            )
            created.append(int(cur.lastrowid))

    # 3. Price Watch & Expiry Alerts
    from app.core.market_prices import compute_price_watch

    pw = compute_price_watch(conn)
    if pw:
        ps = pw["summary"]
        if ps["margin_squeezed_count"] > 0 or ps["cost_spikes_count"] > 0:
            cur = conn.execute(
                """
                INSERT INTO notifications (dataset_id, severity, title, body, payload_json, created_at, is_read)
                VALUES (?, 'warning', ?, ?, ?, ?, 0)
                """,
                (
                    ds_id,
                    f"Price Watch: {ps['margin_squeezed_count']} Margin Guard Alerts",
                    (
                        f"{ps['cost_spikes_count']} supplier cost rises & {ps['margin_squeezed_count']} squeezed margins "
                        f"checked against {pw['as_of_date']} market prices."
                    ),
                    json.dumps({"type": "price_watch", **ps}),
                    now_iso,
                ),
            )
            created.append(int(cur.lastrowid))
        if ps["expiry_risk_count"] > 0:
            cur = conn.execute(
                """
                INSERT INTO notifications (dataset_id, severity, title, body, payload_json, created_at, is_read)
                VALUES (?, 'critical', ?, ?, ?, ?, 0)
                """,
                (
                    ds_id,
                    f"Expiry Alert: {ps['expiry_risk_count']} SKUs Exceeding Shelf Life",
                    "Cover exceeds or nears shelf life — pause bulk buying and run Stock Rescue clearance.",
                    json.dumps({"type": "expiry_alert", "count": ps["expiry_risk_count"]}),
                    now_iso,
                ),
            )
            created.append(int(cur.lastrowid))

    # 4. Check Unsettled Dues
    dues = list_dues(conn)
    unpaid_pay = [d for d in dues if d["direction"] == "to_pay" and not d["is_settled"]]
    unpaid_collect = [d for d in dues if d["direction"] == "to_collect" and not d["is_settled"]]
    if unpaid_pay or unpaid_collect:
        pay_sum = sum(d["amount"] for d in unpaid_pay)
        col_sum = sum(d["amount"] for d in unpaid_collect)
        title = "Market Dues Reminder"
        body = f"Pending dues: Rs {col_sum:,.0f} to collect ({len(unpaid_collect)} parties), Rs {pay_sum:,.0f} to pay ({len(unpaid_pay)} suppliers)."
        cur = conn.execute(
            """
            INSERT INTO notifications (dataset_id, severity, title, body, payload_json, created_at, is_read)
            VALUES (?, 'info', ?, ?, ?, ?, 0)
            """,
            (ds_id, title, body, json.dumps({"type": "dues_check", "to_collect": col_sum, "to_pay": pay_sum}), now_iso),
        )
        created.append(int(cur.lastrowid))

    conn.execute("UPDATE datasets SET auto_sync_at = ? WHERE id = ?", (now_iso, ds_id))
    conn.commit()
    return {"alerts_created": len(created), "notifications": list_notifications(conn)}


def build_auto_warehouse_dispatch(conn: sqlite3.Connection) -> Optional[Dict[str, Any]]:
    """Build an automated warehouse purchase dispatch with SKU names, quantities & delivery-by dates."""
    actions = query_actions(conn)
    if actions is None:
        return None

    prof = get_shop_profile(conn)
    ds_id = actions["dataset_id"]
    ref_str = actions["last_sales_date"] or date.today().isoformat()
    ref_date = date.fromisoformat(ref_str)

    from app.core.market_prices import compute_price_watch

    pw_exp = compute_price_watch(conn)
    expiring_pids = {e["product_id"] for e in (pw_exp["expiry_alerts"] if pw_exp else [])}
    paused_expiring_names: List[str] = []

    # Gather urgent shortage items + upcoming state festival extras (skipping expiring stock)
    by_pid: Dict[str, Dict[str, Any]] = {}
    for it in actions["items"]:
        if it["product_id"] in expiring_pids:
            paused_expiring_names.append(it["product_name"])
            continue
        if it["status"] in ("Critical", "Reorder") and int(it["recommended_order_qty"] or 0) > 0:
            pack = max(1, int(it["pack_size"] or 1))
            units = int(it["recommended_order_qty"])
            boxes = max(1, math.ceil(units / pack))
            lt = max(1, int(it["lead_time_days"] or 7))
            doc = it["days_of_cover"]
            if it["status"] == "Critical":
                deliv = (ref_date + timedelta(days=min(lt, max(1, int(doc or 1))))).isoformat()
                reason = f"Critical: {doc:.1f}d cover left" if doc is not None else "Critical stockout risk"
            else:
                deliv = it["order_by_date"] or (ref_date + timedelta(days=lt)).isoformat()
                reason = "Reorder point reached"
            by_pid[it["product_id"]] = {
                "product_id": it["product_id"],
                "product_name": it["product_name"],
                "category": it["category"],
                "pack_size": pack,
                "boxes_needed": boxes,
                "units_needed": boxes * pack,
                "requested_delivery_date": deliv,
                "estimated_cost": round(float(it["order_cost"] or 0.0), 2),
                "reason_tag": reason,
                "priority": 0 if it["status"] == "Critical" else 1,
            }

    fest = compute_festive_timeline(conn)
    next_fest = fest["events"][0] if fest and fest["events"] else None
    if next_fest and (next_fest["is_active_now"] or next_fest["days_until"] <= 35):
        for fs in next_fest["stocks_needed"]:
            if fs["extra_boxes_to_order"] <= 0 or fs["product_id"] in expiring_pids:
                continue
            pid = fs["product_id"]
            if pid in by_pid:
                cur = by_pid[pid]
                cur["boxes_needed"] = max(cur["boxes_needed"], fs["extra_boxes_to_order"])
                cur["units_needed"] = cur["boxes_needed"] * cur["pack_size"]
                cur["requested_delivery_date"] = min(cur["requested_delivery_date"], fs["order_by_date"])
                cur["reason_tag"] = f"{cur['reason_tag']} + {next_fest['name']}"
            else:
                pack = max(1, int(fs["pack_size"] or 1))
                by_pid[pid] = {
                    "product_id": pid,
                    "product_name": fs["product_name"],
                    "category": fs["category"],
                    "pack_size": pack,
                    "boxes_needed": fs["extra_boxes_to_order"],
                    "units_needed": fs["extra_boxes_to_order"] * pack,
                    "requested_delivery_date": fs["order_by_date"],
                    "estimated_cost": round(float(fs["estimated_cost"] or 0.0), 2),
                    "reason_tag": f"{prof['state']} {next_fest['name']} Prep (+{fs['uplift_pct']}%)",
                    "priority": 2,
                }

    items_list = sorted(by_pid.values(), key=lambda x: (x["priority"], x["requested_delivery_date"], -x["estimated_cost"]))
    total_boxes = sum(x["boxes_needed"] for x in items_list)
    total_cost = round(sum(x["estimated_cost"] for x in items_list), 2)
    earliest_delivery = min((x["requested_delivery_date"] for x in items_list), default=ref_str)

    header = (
        f"WAREHOUSE SUPPLY DEMAND — {prof['shop_name']} ({prof['state']})\n"
        f"Requested by: {prof['owner_name']} | Date: {ref_str}\n"
        + (f"Includes {prof['state']} prep for: {next_fest['name']}\n" if next_fest and next_fest["days_until"] <= 35 else "")
    )
    lines = [
        f"{idx}. {x['product_name']} — {x['boxes_needed']} Boxes ({x['units_needed']} pcs) | Deliver on or before: {x['requested_delivery_date']} ({x['reason_tag']})"
        for idx, x in enumerate(items_list[:20], start=1)
    ]
    footer = (
        f"\nTotal: {total_boxes} Boxes across {len(items_list)} SKUs | Est. Purchase Value: Rs. {total_cost:,.0f}\n"
        "Please confirm dispatch schedule and delivery date."
    )
    message_text = header + "\n" + ("\n".join(lines) if lines else "All items covered cleanly — no warehouse dispatch needed today.") + footer

    digits_phone = re.sub(r"\D", "", prof.get("warehouse_phone") or "")
    if len(digits_phone) == 10:
        digits_phone = "91" + digits_phone
    wa_url = (
        f"https://wa.me/{digits_phone}?text={quote(message_text)}"
        if digits_phone
        else f"https://wa.me/?text={quote(message_text)}"
    )

    last_disp = conn.execute(
        "SELECT * FROM warehouse_dispatches WHERE dataset_id = ? ORDER BY id DESC LIMIT 1",
        (ds_id,),
    ).fetchone()
    history_rows = conn.execute(
        """
        SELECT
            id, shop_name, state, warehouse_phone, total_boxes, total_cost,
            status, bot_status, wa_message_id, supplier_eta_date,
            approval_channel, supplier_notes, sent_at, supplier_confirmed_at,
            delivered_at, approved_at
        FROM warehouse_dispatches
        WHERE dataset_id = ?
        ORDER BY id DESC LIMIT 10
        """,
        (ds_id,),
    ).fetchall()

    return {
        "dataset_id": ds_id,
        "shop_name": prof["shop_name"],
        "owner_name": prof["owner_name"],
        "state": prof["state"],
        "warehouse_phone": prof["warehouse_phone"],
        "earliest_delivery_date": earliest_delivery,
        "total_items": len(items_list),
        "total_boxes": total_boxes,
        "total_cost": total_cost,
        "paused_expiring_items": paused_expiring_names,
        "message_text": message_text,
        "wa_me_url": wa_url,
        "auto_sent": False,
        "last_approved_at": last_disp["approved_at"] if last_disp else None,
        "items": items_list,
        "recent_dispatches": [dict(r) for r in history_rows],
    }


def approve_warehouse_dispatch(
    conn: sqlite3.Connection,
    approval_channel: str = "web_ui",
) -> Optional[Dict[str, Any]]:
    """Record owner's explicit approval for a prepared warehouse WhatsApp query."""
    plan = build_auto_warehouse_dispatch(conn)
    if plan is None:
        return None
    now_iso = _now_iso()
    conn.execute(
        """
        INSERT INTO warehouse_dispatches (
            dataset_id, shop_name, owner_name, state, warehouse_phone,
            message_text, total_boxes, total_cost, status, items_json,
            approval_channel, bot_status, created_at, approved_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'approved_whatsapp', ?, ?, 'approved_pending_send', ?, ?)
        """,
        (
            plan["dataset_id"],
            plan["shop_name"],
            plan["owner_name"],
            plan["state"],
            plan["warehouse_phone"],
            plan["message_text"],
            plan["total_boxes"],
            plan["total_cost"],
            json.dumps(plan["items"]),
            approval_channel,
            now_iso,
            now_iso,
        ),
    )
    conn.execute("UPDATE datasets SET auto_sync_at = ? WHERE id = ?", (now_iso, plan["dataset_id"]))
    conn.commit()
    return build_auto_warehouse_dispatch(conn)


def get_sync_status(conn: sqlite3.Connection) -> Dict[str, Any]:
    """Return lightweight live sync & alert summary for automatic dashboard updates."""
    prof = get_shop_profile(conn)
    ds_id = get_active_dataset_id(conn)
    if ds_id is None:
        return {
            "dataset_id": None,
            "dataset_name": None,
            "auto_sync_at": None,
            "shop_name": prof["shop_name"],
            "owner_name": prof["owner_name"],
            "state": prof["state"],
            "unread_notifications": 0,
            "critical_count": 0,
            "price_alert_count": 0,
            "expiry_alert_count": 0,
            "next_festival_name": None,
            "next_festival_order_by": None,
        }
    ds = conn.execute("SELECT name, auto_sync_at FROM datasets WHERE id = ?", (ds_id,)).fetchone()
    unread = int(
        conn.execute(
            "SELECT COUNT(*) FROM notifications WHERE dataset_id = ? AND is_read = 0",
            (ds_id,),
        ).fetchone()[0]
    )
    crit = int(
        conn.execute(
            "SELECT COUNT(*) FROM product_decisions WHERE dataset_id = ? AND status = 'Critical'",
            (ds_id,),
        ).fetchone()[0]
    )
    from app.core.market_prices import compute_price_watch

    pw = compute_price_watch(conn)
    fest = compute_festive_timeline(conn)
    nxt = fest["events"][0] if fest and fest["events"] else None
    return {
        "dataset_id": ds_id,
        "dataset_name": ds["name"] if ds else None,
        "auto_sync_at": ds["auto_sync_at"] if ds else None,
        "shop_name": prof["shop_name"],
        "owner_name": prof["owner_name"],
        "state": prof["state"],
        "unread_notifications": unread,
        "critical_count": crit,
        "price_alert_count": pw["summary"]["margin_squeezed_count"] if pw else 0,
        "expiry_alert_count": pw["summary"]["expiry_risk_count"] if pw else 0,
        "next_festival_name": nxt["name"] if nxt else None,
        "next_festival_order_by": nxt["order_by_date"] if nxt else None,
    }


def list_notifications(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
    ds_id = get_active_dataset_id(conn)
    if ds_id is None:
        return []
    rows = conn.execute(
        "SELECT * FROM notifications WHERE dataset_id = ? ORDER BY id DESC LIMIT 30",
        (ds_id,),
    ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["payload"] = json.loads(d.pop("payload_json", "{}"))
        d["is_read"] = bool(d["is_read"])
        out.append(d)
    return out
