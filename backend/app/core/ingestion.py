"""Dataset ingestion, SQLite persistence, daily aggregation, and pipeline execution."""

from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from app.core.anomalies import AnomalyDetectionOutput, detect_anomalies_and_clean
from app.core.decisions import build_template_explanation, evaluate_product_decision
from app.core.explainer import generate_verified_explanation
from app.core.forecasting import (
    ForecastResult,
    SkuSeriesInput,
    build_daily_series,
    run_competing_forecasts,
)
from app.core.validation import (
    CANONICAL_SCHEMAS,
    FileValidationResult,
    read_csv_headers_and_rows,
    suggest_column_mapping,
    validate_inventory_csv,
    validate_products_csv,
    validate_sales_csv,
)
from app.db.database import get_active_dataset_id

STATUS_SORT_ORDER = {
    "Critical": 0,
    "Reorder": 1,
    "Needs Stock Count": 2,
    "Forecast Only": 3,
    "Insufficient Data": 4,
    "Slow": 5,
    "Dead": 6,
    "Healthy": 7,
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def inspect_csv_payload(
    files: Dict[str, Tuple[str, bytes]],
) -> List[Dict[str, Any]]:
    """Inspect uploaded CSV headers and suggest canonical column mappings."""
    results: List[Dict[str, Any]] = []
    for file_type, (filename, raw_bytes) in files.items():
        headers, rows = read_csv_headers_and_rows(raw_bytes)
        schema = CANONICAL_SCHEMAS[file_type]
        suggested = suggest_column_mapping(file_type, headers) if headers else {
            c: None for c in schema["required"] + schema["optional"]
        }
        missing_required = [c for c in schema["required"] if not suggested.get(c)]
        results.append(
            {
                "file_type": file_type,
                "filename": filename,
                "headers": headers,
                "required_columns": schema["required"],
                "optional_columns": schema["optional"],
                "suggested_mapping": suggested,
                "missing_required": missing_required,
                "sample_rows": rows[:3],
                "row_preview_count": len(rows),
                "is_empty": len(headers) == 0 or len(rows) == 0,
            }
        )
    return results


def _insert_batch_and_issues(
    conn: sqlite3.Connection,
    dataset_id: int,
    res: FileValidationResult,
    now_iso: str,
) -> int:
    cur = conn.execute(
        """
        INSERT INTO upload_batches (
            dataset_id, file_type, filename, column_mapping_json,
            rows_read, accepted_count, flagged_count, rejected_count,
            raw_sales_value, loaded_sales_value, rejected_sales_value,
            qty_times_price_value, status, block_reason, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            dataset_id,
            res.file_type,
            res.filename,
            json.dumps(res.column_mapping),
            res.rows_read,
            res.accepted_count,
            res.flagged_count,
            res.rejected_count,
            res.raw_sales_value,
            res.loaded_sales_value,
            res.rejected_sales_value,
            res.qty_times_price_value,
            res.status,
            res.block_reason,
            now_iso,
        ),
    )
    batch_id = int(cur.lastrowid)
    if res.issues:
        conn.executemany(
            """
            INSERT INTO upload_row_issues (
                batch_id, row_number, disposition, issue_codes_json, reason, raw_row_json
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    batch_id,
                    issue.row_number,
                    issue.disposition,
                    json.dumps(issue.issue_codes),
                    issue.reason,
                    json.dumps(issue.raw_row),
                )
                for issue in res.issues
            ],
        )
    return batch_id


def ingest_files(
    conn: sqlite3.Connection,
    files: Dict[str, Tuple[str, bytes]],
    column_mappings: Optional[Dict[str, Dict[str, Optional[str]]]] = None,
    dataset_name: Optional[str] = None,
) -> Dict[str, Any]:
    """Validate, persist, aggregate, forecast, and generate decisions for uploaded CSVs."""
    mappings = column_mappings or {}
    now_iso = _now_iso()

    # Create fresh dataset when sales is uploaded or no active dataset exists
    active_id = get_active_dataset_id(conn)
    creating_new = ("sales" in files) or (active_id is None)
    if creating_new:
        conn.execute("UPDATE datasets SET is_active = 0 WHERE is_active = 1")
        dname = dataset_name or f"Shop Upload ({datetime.now().strftime('%d %b %H:%M')})"
        cur = conn.execute(
            "INSERT INTO datasets (name, created_at, is_active) VALUES (?, ?, 1)",
            (dname, now_iso),
        )
        dataset_id = int(cur.lastrowid)
    else:
        assert active_id is not None
        dataset_id = active_id

    # 1. Validate products first so sales knows catalog membership
    known_product_ids: Optional[Set[str]] = None
    prod_res: Optional[FileValidationResult] = None
    if "products" in files:
        fname, raw = files["products"]
        prod_res = validate_products_csv(raw, fname, mappings.get("products"))
        _insert_batch_and_issues(conn, dataset_id, prod_res, now_iso)
        if prod_res.status == "loaded":
            conn.execute("DELETE FROM products WHERE dataset_id = ?", (dataset_id,))
            conn.executemany(
                """
                INSERT INTO products (
                    dataset_id, product_id, product_name, category,
                    pack_size, shelf_life_days, launch_date,
                    is_unknown_placeholder, is_archived, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 0, 0, ?, ?)
                """,
                [
                    (
                        dataset_id,
                        r["product_id"],
                        r["product_name"],
                        r["category"],
                        r["pack_size"],
                        r["shelf_life_days"],
                        r["launch_date"],
                        now_iso,
                        now_iso,
                    )
                    for r in prod_res.parsed_rows
                ],
            )
            conn.execute("UPDATE datasets SET has_products = 1 WHERE id = ?", (dataset_id,))
            known_product_ids = {r["product_id"] for r in prod_res.parsed_rows}
    else:
        existing_prods = conn.execute(
            "SELECT product_id FROM products WHERE dataset_id = ? AND is_unknown_placeholder = 0",
            (dataset_id,),
        ).fetchall()
        if existing_prods:
            known_product_ids = {r["product_id"] for r in existing_prods}

    # 2. Validate inventory
    inv_res: Optional[FileValidationResult] = None
    if "inventory" in files:
        fname, raw = files["inventory"]
        inv_res = validate_inventory_csv(raw, fname, mappings.get("inventory"))
        _insert_batch_and_issues(conn, dataset_id, inv_res, now_iso)
        if inv_res.status == "loaded":
            prior_costs = {
                r["product_id"]: float(r["unit_cost"])
                for r in conn.execute(
                    "SELECT product_id, unit_cost FROM inventory WHERE dataset_id = ?",
                    (dataset_id,),
                ).fetchall()
                if r["unit_cost"] is not None
            }
            conn.execute("DELETE FROM inventory WHERE dataset_id = ?", (dataset_id,))
            conn.executemany(
                """
                INSERT INTO inventory (
                    dataset_id, product_id, current_stock, reorder_level,
                    unit_cost, lead_time_days, lead_time_assumed,
                    stock_is_negative, on_order_qty, mrp, prev_unit_cost, expiry_date, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        dataset_id,
                        r["product_id"],
                        r["current_stock"],
                        r["reorder_level"],
                        r["unit_cost"],
                        r["lead_time_days"],
                        r["lead_time_assumed"],
                        r["stock_is_negative"],
                        r["on_order_qty"],
                        r.get("mrp"),
                        prior_costs.get(r["product_id"])
                        if prior_costs.get(r["product_id"]) is not None
                        and abs(prior_costs[r["product_id"]] - r["unit_cost"]) > 1e-4
                        else None,
                        r.get("expiry_date"),
                        now_iso,
                    )
                    for r in inv_res.parsed_rows
                ],
            )
            conn.execute("UPDATE datasets SET has_inventory = 1 WHERE id = ?", (dataset_id,))
            # Ensure inventory-only SKUs have product stubs if products.csv wasn't uploaded
            for r in inv_res.parsed_rows:
                pid = r["product_id"]
                conn.execute(
                    """
                    INSERT OR IGNORE INTO products (
                        dataset_id, product_id, product_name, category,
                        pack_size, is_unknown_placeholder, is_archived, created_at, updated_at
                    ) VALUES (?, ?, ?, 'Uncategorized', 1, 0, 0, ?, ?)
                    """,
                    (dataset_id, pid, pid, now_iso, now_iso),
                )

    # 3. Validate sales
    sales_res: Optional[FileValidationResult] = None
    if "sales" in files:
        fname, raw = files["sales"]
        sales_res = validate_sales_csv(
            raw, fname, known_product_ids=known_product_ids, user_mapping=mappings.get("sales")
        )
        sales_batch_id = _insert_batch_and_issues(conn, dataset_id, sales_res, now_iso)
        if sales_res.status == "loaded":
            conn.execute("DELETE FROM sales_raw WHERE dataset_id = ?", (dataset_id,))
            conn.executemany(
                """
                INSERT INTO sales_raw (
                    dataset_id, batch_id, row_number, date, product_id,
                    quantity, selling_price, sales_value, transaction_id,
                    disposition, is_duplicate_skipped, value_mismatch
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        dataset_id,
                        sales_batch_id,
                        r["row_number"],
                        r["date"],
                        r["product_id"],
                        r["quantity"],
                        r["selling_price"],
                        r["sales_value"],
                        r["transaction_id"],
                        r["disposition"],
                        r["is_duplicate_skipped"],
                        r["value_mismatch"],
                    )
                    for r in sales_res.parsed_rows
                ],
            )
            conn.execute("UPDATE datasets SET has_sales = 1 WHERE id = ?", (dataset_id,))

            # Ensure all product_ids in sales exist in products (unknown placeholders if products.csv loaded)
            sales_pids = {r["product_id"] for r in sales_res.parsed_rows}
            for pid in sorted(sales_pids):
                is_unknown = 1 if (known_product_ids is not None and pid not in known_product_ids) else 0
                pname = f"Unknown SKU ({pid})" if is_unknown else pid
                cat = "Unknown" if is_unknown else "Uncategorized"
                conn.execute(
                    """
                    INSERT OR IGNORE INTO products (
                        dataset_id, product_id, product_name, category,
                        pack_size, is_unknown_placeholder, is_archived, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, 1, ?, 0, ?, ?)
                    """,
                    (dataset_id, pid, pname, cat, is_unknown, now_iso, now_iso),
                )

    # Rebuild daily aggregation, forecasts, and decisions whenever dataset has sales
    ds_row = conn.execute("SELECT * FROM datasets WHERE id = ?", (dataset_id,)).fetchone()
    if ds_row and ds_row["has_sales"]:
        rebuild_daily_and_decisions(conn, dataset_id)

    conn.execute("UPDATE datasets SET auto_sync_at = ? WHERE id = ?", (now_iso, dataset_id))
    from app.core.extras import run_autonomous_agent_check

    if ds_row and ds_row["has_sales"]:
        run_autonomous_agent_check(conn, dedupe=True)

    conn.commit()
    return get_quality_report(conn, dataset_id)


def _prepare_sku_context(
    conn: sqlite3.Connection,
    dataset_id: int,
) -> Optional[Dict[str, Any]]:
    """Load daily sales, build zero-filled series, and run anomaly detection for all SKUs."""
    ds_info = conn.execute(
        "SELECT has_inventory, last_sales_date FROM datasets WHERE id = ?",
        (dataset_id,),
    ).fetchone()
    if not ds_info:
        return None

    daily_rows = conn.execute(
        "SELECT product_id, date, quantity_sold, avg_selling_price FROM sales_daily WHERE dataset_id = ? ORDER BY date ASC",
        (dataset_id,),
    ).fetchall()
    if not daily_rows:
        return None

    by_prod_daily: Dict[str, Dict[date, float]] = {}
    latest_price_by_prod: Dict[str, float] = {}
    all_dates: List[date] = []
    for r in daily_rows:
        pid = r["product_id"]
        d_obj = date.fromisoformat(r["date"])
        all_dates.append(d_obj)
        by_prod_daily.setdefault(pid, {})[d_obj] = float(r["quantity_sold"])
        latest_price_by_prod[pid] = float(r["avg_selling_price"])

    dataset_min_date = min(all_dates)
    last_sales_date = max(all_dates)
    has_inventory_data = bool(ds_info["has_inventory"])

    inv_rows = conn.execute("SELECT * FROM inventory WHERE dataset_id = ?", (dataset_id,)).fetchall()
    inv_by_pid = {r["product_id"]: dict(r) for r in inv_rows}

    prod_rows = conn.execute(
        "SELECT * FROM products WHERE dataset_id = ? AND is_archived = 0 ORDER BY product_id ASC",
        (dataset_id,),
    ).fetchall()

    sku_inputs: List[SkuSeriesInput] = []
    anomaly_by_pid: Dict[str, AnomalyDetectionOutput] = {}
    days_since_last_by_pid: Dict[str, int] = {}
    dates_by_pid: Dict[str, List[date]] = {}
    raw_values_by_pid: Dict[str, Any] = {}
    prod_by_pid = {r["product_id"]: dict(r) for r in prod_rows}

    for prod in prod_rows:
        pid = prod["product_id"]
        daily_map = by_prod_daily.get(pid, {})
        sale_dates_pos = [d for d, q in daily_map.items() if q > 0]
        first_sale_date = min(daily_map.keys()) if daily_map else None
        last_pos_date = max(sale_dates_pos) if sale_dates_pos else None
        days_since_last_by_pid[pid] = (last_sales_date - last_pos_date).days if last_pos_date else 999

        launch_str = prod["launch_date"]
        launch_d = date.fromisoformat(launch_str) if launch_str else None
        if launch_d is not None and launch_d >= dataset_min_date:
            eff_start = min(launch_d, first_sale_date) if first_sale_date else launch_d
        elif first_sale_date is not None:
            eff_start = min(dataset_min_date, first_sale_date) if launch_d else first_sale_date
        else:
            eff_start = last_sales_date + timedelta(days=1)

        if eff_start > last_sales_date:
            dates: List[date] = []
            raw_vals = build_daily_series({}, last_sales_date, last_sales_date)[1][:0]
        else:
            dates, raw_vals = build_daily_series(daily_map, eff_start, last_sales_date)

        inv = inv_by_pid.get(pid)
        cur_stock = inv["current_stock"] if (has_inventory_data and inv is not None) else None
        anom_out = detect_anomalies_and_clean(dates, raw_vals, current_stock=cur_stock)

        dates_by_pid[pid] = dates
        raw_values_by_pid[pid] = raw_vals
        anomaly_by_pid[pid] = anom_out
        sku_inputs.append(
            SkuSeriesInput(
                product_id=pid,
                category=prod["category"],
                selling_price=latest_price_by_prod.get(pid, 0.0),
                dates=dates,
                cleaned_values=anom_out.cleaned_values,
                censored_mask=anom_out.censored_mask,
            )
        )

    return {
        "dataset_min_date": dataset_min_date,
        "last_sales_date": last_sales_date,
        "has_inventory_data": has_inventory_data,
        "inv_by_pid": inv_by_pid,
        "prod_by_pid": prod_by_pid,
        "latest_price_by_pid": latest_price_by_prod,
        "days_since_last_by_pid": days_since_last_by_pid,
        "dates_by_pid": dates_by_pid,
        "raw_values_by_pid": raw_values_by_pid,
        "anomaly_by_pid": anomaly_by_pid,
        "sku_inputs": sku_inputs,
    }


def rebuild_daily_and_decisions(
    conn: sqlite3.Connection,
    dataset_id: int,
    horizon_days: int = 30,
) -> None:
    """Aggregate sales_raw -> sales_daily, detect anomalies, compete ML models & build decisions."""
    now_iso = _now_iso()
    conn.execute("DELETE FROM sales_daily WHERE dataset_id = ?", (dataset_id,))
    conn.execute("DELETE FROM anomalies WHERE dataset_id = ?", (dataset_id,))
    conn.execute("DELETE FROM forecasts WHERE dataset_id = ?", (dataset_id,))
    conn.execute("DELETE FROM product_decisions WHERE dataset_id = ?", (dataset_id,))

    agg_rows = conn.execute(
        """
        SELECT
            product_id,
            date,
            SUM(quantity) AS net_qty,
            SUM(sales_value) AS total_rev,
            SUM(CASE WHEN quantity > 0 THEN quantity * selling_price ELSE 0 END) AS pos_qty_price,
            SUM(CASE WHEN quantity > 0 THEN quantity ELSE 0 END) AS pos_qty,
            MAX(selling_price) AS max_price
        FROM sales_raw
        WHERE dataset_id = ? AND is_duplicate_skipped = 0
        GROUP BY product_id, date
        """,
        (dataset_id,),
    ).fetchall()

    if not agg_rows:
        return

    daily_inserts = []
    all_dates: List[date] = []
    for r in agg_rows:
        pid = r["product_id"]
        d_obj = date.fromisoformat(r["date"])
        all_dates.append(d_obj)
        net_qty = float(r["net_qty"])
        qty_sold = max(0.0, net_qty)
        rev = float(r["total_rev"])
        pos_qty = float(r["pos_qty"])
        avg_price = (float(r["pos_qty_price"]) / pos_qty) if pos_qty > 0 else float(r["max_price"] or 0.0)
        daily_inserts.append((dataset_id, pid, r["date"], qty_sold, net_qty, rev, round(avg_price, 2), 0))

    conn.executemany(
        """
        INSERT INTO sales_daily (
            dataset_id, product_id, date, quantity_sold, net_quantity,
            revenue, avg_selling_price, is_stockout_suspected
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        daily_inserts,
    )

    last_sales_date = max(all_dates)
    conn.execute(
        "UPDATE datasets SET last_sales_date = ? WHERE id = ?",
        (last_sales_date.isoformat(), dataset_id),
    )

    ctx = _prepare_sku_context(conn, dataset_id)
    if not ctx:
        return

    forecast_map: Dict[str, ForecastResult] = run_competing_forecasts(
        ctx["sku_inputs"], horizon_days=horizon_days
    )

    # Apply upcoming owner-configured festival/event uplift ("Tell It What's Coming")
    event_rows = conn.execute(
        """
        SELECT name, uplift_pct, source
        FROM events
        WHERE dataset_id = ? AND end_date >= ?
        ORDER BY start_date ASC
        """,
        (dataset_id, last_sales_date.isoformat()),
    ).fetchall()
    event_uplift_pct = round(sum(float(e["uplift_pct"] or 0.0) for e in event_rows), 1)
    event_note = (
        ", ".join(f"{e['name']} (+{e['uplift_pct']}% {e['source']})" for e in event_rows)
        if event_rows
        else ""
    )

    anomaly_inserts = []
    stockout_updates = []
    forecast_inserts = []
    decision_inserts = []

    for pid, prod in ctx["prod_by_pid"].items():
        anom_out: AnomalyDetectionOutput = ctx["anomaly_by_pid"][pid]
        dates_list = ctx["dates_by_pid"][pid]
        for anom in anom_out.anomalies:
            anomaly_inserts.append(
                (
                    dataset_id,
                    pid,
                    anom["date"],
                    anom["anomaly_type"],
                    anom["robust_z"],
                    anom["pct_change"],
                    json.dumps(anom["details"]),
                )
            )
        for d_obj, is_cens in zip(dates_list, anom_out.censored_mask):
            if is_cens:
                stockout_updates.append((dataset_id, pid, d_obj.isoformat()))

        fc = forecast_map[pid]
        adj_daily = fc.daily_demand
        adj_total = fc.total_forecast
        adj_p10 = fc.p10_total
        adj_p90 = fc.p90_total
        adj_traj = fc.daily_forecast
        if fc.forecast_allowed and adj_daily is not None and event_uplift_pct > 0:
            mult = 1.0 + (event_uplift_pct / 100.0)
            adj_daily = round(adj_daily * mult, 4)
            adj_total = round((adj_total or 0.0) * mult, 2)
            adj_p10 = round((adj_p10 or 0.0) * mult, 2)
            adj_p90 = round((adj_p90 or 0.0) * mult, 2)
            adj_traj = [round(v * mult, 4) for v in adj_traj]

        forecast_inserts.append(
            (
                dataset_id,
                pid,
                horizon_days,
                fc.winning_model,
                fc.confidence,
                int(fc.forecast_allowed),
                fc.insufficient_reason,
                fc.history_days,
                adj_daily,
                fc.daily_error,
                adj_total,
                adj_p10,
                adj_p90,
                fc.backtest_wape,
                fc.baseline_wape,
                json.dumps(fc.model_scores),
                json.dumps(adj_traj),
                now_iso,
            )
        )

        inv = ctx["inv_by_pid"].get(pid)
        dec = evaluate_product_decision(
            product_id=pid,
            product_name=prod["product_name"],
            reference_date=last_sales_date,
            daily_demand=adj_daily,
            daily_error=fc.daily_error,
            forecast_allowed=fc.forecast_allowed,
            confidence=fc.confidence,
            insufficient_reason=fc.insufficient_reason,
            days_since_last_sale=ctx["days_since_last_by_pid"][pid],
            selling_price=ctx["latest_price_by_pid"].get(pid, 0.0),
            pack_size=int(prod["pack_size"] or 1),
            has_inventory_data=ctx["has_inventory_data"] and (inv is not None),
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
        if event_uplift_pct > 0 and fc.forecast_allowed:
            dec.facts["event_uplift_pct"] = event_uplift_pct
            dec.facts["event_note"] = event_note
        decision_inserts.append(
            (
                dataset_id,
                pid,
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
                "template",
            )
        )

    if anomaly_inserts:
        conn.executemany(
            """
            INSERT INTO anomalies (
                dataset_id, product_id, date, anomaly_type, robust_z, pct_change, details_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            anomaly_inserts,
        )
    if stockout_updates:
        conn.executemany(
            "UPDATE sales_daily SET is_stockout_suspected = 1 WHERE dataset_id = ? AND product_id = ? AND date = ?",
            stockout_updates,
        )
    conn.executemany(
        """
        INSERT INTO forecasts (
            dataset_id, product_id, horizon_days, winning_model, confidence,
            forecast_allowed, insufficient_reason, history_days,
            daily_demand, daily_error, total_forecast, p10_total, p90_total,
            backtest_wape, baseline_wape, model_scores_json, daily_forecast_json, computed_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        forecast_inserts,
    )
    conn.executemany(
        """
        INSERT INTO product_decisions (
            dataset_id, product_id, status, days_of_cover, reorder_point,
            raw_order_qty, recommended_order_qty, order_cost, order_by_date,
            margin_per_unit, margin_at_risk, cash_tied_up, days_since_last_sale,
            stock_advice_disabled, facts_json, explanation_text, explanation_source
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        decision_inserts,
    )


def get_quality_report(
    conn: sqlite3.Connection,
    dataset_id: Optional[int] = None,
) -> Dict[str, Any]:
    """Assemble per-file ingestion accounting, health score, and row-level issues."""
    ds_id = dataset_id or get_active_dataset_id(conn)
    if ds_id is None:
        return {
            "dataset_id": None,
            "dataset_name": None,
            "health_score": 0.0,
            "has_sales": False,
            "has_inventory": False,
            "has_products": False,
            "last_sales_date": None,
            "files": [],
            "issues": [],
            "unknown_products": [],
        }

    ds = conn.execute("SELECT * FROM datasets WHERE id = ?", (ds_id,)).fetchone()
    batches = conn.execute(
        """
        SELECT * FROM upload_batches
        WHERE dataset_id = ?
        ORDER BY id DESC
        """,
        (ds_id,),
    ).fetchall()

    # Keep latest batch per file_type in display order sales, inventory, products
    latest_by_type: Dict[str, sqlite3.Row] = {}
    for b in batches:
        if b["file_type"] not in latest_by_type:
            latest_by_type[b["file_type"]] = b

    ordered_batches = [
        latest_by_type[ft]
        for ft in ("sales", "inventory", "products")
        if ft in latest_by_type
    ]

    files_out = []
    batch_ids: List[int] = []
    total_read = 0
    total_accepted = 0
    blocked_penalty = 0
    for b in ordered_batches:
        batch_ids.append(int(b["id"]))
        total_read += int(b["rows_read"])
        total_accepted += int(b["accepted_count"])
        if b["status"] == "blocked":
            blocked_penalty += 25
        files_out.append(
            {
                "batch_id": int(b["id"]),
                "file_type": b["file_type"],
                "filename": b["filename"],
                "status": b["status"],
                "block_reason": b["block_reason"],
                "rows_read": int(b["rows_read"]),
                "accepted_count": int(b["accepted_count"]),
                "flagged_count": int(b["flagged_count"]),
                "rejected_count": int(b["rejected_count"]),
                "raw_sales_value": float(b["raw_sales_value"]),
                "loaded_sales_value": float(b["loaded_sales_value"]),
                "rejected_sales_value": float(b["rejected_sales_value"]),
                "qty_times_price_value": float(b["qty_times_price_value"]),
                "column_mapping": json.loads(b["column_mapping_json"]),
            }
        )

    issues_out = []
    if batch_ids:
        placeholders = ",".join("?" for _ in batch_ids)
        issue_rows = conn.execute(
            f"""
            SELECT uri.*, ub.file_type
            FROM upload_row_issues uri
            JOIN upload_batches ub ON ub.id = uri.batch_id
            WHERE uri.batch_id IN ({placeholders})
            ORDER BY uri.id ASC
            LIMIT 500
            """,
            batch_ids,
        ).fetchall()
        for ir in issue_rows:
            issues_out.append(
                {
                    "id": int(ir["id"]),
                    "batch_id": int(ir["batch_id"]),
                    "file_type": ir["file_type"],
                    "row_number": int(ir["row_number"]),
                    "disposition": ir["disposition"],
                    "issue_codes": json.loads(ir["issue_codes_json"]),
                    "reason": ir["reason"],
                    "raw_row": json.loads(ir["raw_row_json"]),
                }
            )

    unknown_rows = conn.execute(
        "SELECT product_id FROM products WHERE dataset_id = ? AND is_unknown_placeholder = 1",
        (ds_id,),
    ).fetchall()

    if total_read > 0:
        base_score = (total_accepted / total_read) * 100.0
        health_score = round(max(0.0, base_score - blocked_penalty), 1)
    else:
        health_score = 0.0

    return {
        "dataset_id": ds_id,
        "dataset_name": ds["name"] if ds else None,
        "health_score": health_score,
        "has_sales": bool(ds["has_sales"]) if ds else False,
        "has_inventory": bool(ds["has_inventory"]) if ds else False,
        "has_products": bool(ds["has_products"]) if ds else False,
        "last_sales_date": ds["last_sales_date"] if ds else None,
        "files": files_out,
        "issues": issues_out,
        "unknown_products": [r["product_id"] for r in unknown_rows],
    }


def query_actions(
    conn: sqlite3.Connection,
    status_filter: Optional[str] = None,
    search: Optional[str] = None,
    lang: str = "en",
) -> Optional[Dict[str, Any]]:
    """Query ranked product actions and KPI summary for the active dataset."""
    ds_id = get_active_dataset_id(conn)
    if ds_id is None:
        return None
    ds = conn.execute("SELECT * FROM datasets WHERE id = ?", (ds_id,)).fetchone()
    if not ds or not ds["has_sales"]:
        return None

    rows = conn.execute(
        """
        SELECT
            p.product_id, p.product_name, p.category, p.pack_size, p.shelf_life_days, p.is_unknown_placeholder,
            inv.current_stock, inv.reorder_level, inv.unit_cost, inv.lead_time_days,
            inv.lead_time_assumed, inv.on_order_qty, inv.expiry_date,
            f.winning_model, f.confidence, f.forecast_allowed, f.insufficient_reason,
            f.history_days, f.daily_demand, f.daily_error,
            pd.status, pd.days_of_cover, pd.reorder_point, pd.raw_order_qty,
            pd.recommended_order_qty, pd.order_cost, pd.order_by_date,
            pd.margin_per_unit, pd.margin_at_risk, pd.cash_tied_up,
            pd.days_since_last_sale, pd.stock_advice_disabled,
            pd.facts_json, pd.explanation_text, pd.explanation_source
        FROM products p
        JOIN product_decisions pd
          ON pd.dataset_id = p.dataset_id AND pd.product_id = p.product_id
        LEFT JOIN forecasts f
          ON f.dataset_id = p.dataset_id AND f.product_id = p.product_id AND f.horizon_days = 30
        LEFT JOIN inventory inv
          ON inv.dataset_id = p.dataset_id AND inv.product_id = p.product_id
        WHERE p.dataset_id = ? AND p.is_archived = 0
        """,
        (ds_id,),
    ).fetchall()

    # Latest selling price map
    price_rows = conn.execute(
        """
        SELECT product_id, avg_selling_price
        FROM sales_daily sd
        WHERE dataset_id = ?
          AND date = (SELECT MAX(date) FROM sales_daily s2 WHERE s2.dataset_id = sd.dataset_id AND s2.product_id = sd.product_id)
        """,
        (ds_id,),
    ).fetchall()
    price_map = {r["product_id"]: float(r["avg_selling_price"]) for r in price_rows}

    anom_rows = conn.execute(
        "SELECT product_id, anomaly_type FROM anomalies WHERE dataset_id = ?",
        (ds_id,),
    ).fetchall()
    anom_pids = {r["product_id"] for r in anom_rows}
    stockout_pids = {r["product_id"] for r in anom_rows if r["anomaly_type"] == "stockout_run"}

    all_items: List[Dict[str, Any]] = []
    for r in rows:
        pid = r["product_id"]
        exp_text = r["explanation_text"]
        if lang in ("hi", "or") and r["facts_json"] and not r["stock_advice_disabled"] and r["forecast_allowed"]:
            facts_dict = json.loads(r["facts_json"])
            exp_text = build_template_explanation(
                facts_dict,
                is_unknown_product=bool(r["is_unknown_placeholder"]),
                lang=lang,
            )
        days_to_exp = None
        if r["expiry_date"]:
            try:
                days_to_exp = (date.fromisoformat(r["expiry_date"]) - date.fromisoformat(ds["last_sales_date"])).days
            except (ValueError, TypeError):
                days_to_exp = None
        all_items.append(
            {
                "product_id": pid,
                "product_name": r["product_name"],
                "category": r["category"],
                "status": r["status"],
                "confidence": r["confidence"] or "none",
                "forecast_allowed": bool(r["forecast_allowed"]),
                "insufficient_reason": r["insufficient_reason"],
                "winning_model": r["winning_model"] or "none",
                "history_days": int(r["history_days"] or 0),
                "current_stock": r["current_stock"],
                "on_order_qty": int(r["on_order_qty"] or 0),
                "pack_size": int(r["pack_size"] or 1),
                "shelf_life_days": int(r["shelf_life_days"]) if r["shelf_life_days"] is not None else None,
                "expiry_date": r["expiry_date"],
                "days_to_expiry": days_to_exp,
                "lead_time_days": int(r["lead_time_days"] or 7),
                "lead_time_assumed": bool(r["lead_time_assumed"]),
                "days_of_cover": r["days_of_cover"],
                "daily_demand": r["daily_demand"],
                "daily_error": r["daily_error"],
                "reorder_point": r["reorder_point"],
                "file_reorder_level": float(r["reorder_level"] or 0.0),
                "raw_order_qty": r["raw_order_qty"],
                "recommended_order_qty": int(r["recommended_order_qty"] or 0),
                "order_cost": float(r["order_cost"] or 0.0),
                "order_by_date": r["order_by_date"],
                "selling_price": round(price_map.get(pid, 0.0), 2),
                "unit_cost": float(r["unit_cost"] or 0.0),
                "margin_per_unit": float(r["margin_per_unit"] or 0.0),
                "margin_at_risk": float(r["margin_at_risk"] or 0.0),
                "cash_tied_up": float(r["cash_tied_up"] or 0.0),
                "days_since_last_sale": r["days_since_last_sale"],
                "stock_advice_disabled": bool(r["stock_advice_disabled"]),
                "is_unknown_placeholder": bool(r["is_unknown_placeholder"]),
                "has_anomaly": pid in anom_pids,
                "has_stockout_flag": pid in stockout_pids,
                "explanation_text": exp_text,
                "explanation_source": r["explanation_source"] or "template",
            }
        )

    # Sort: Critical/Reorder by margin_at_risk desc, Slow/Dead by cash_tied_up desc
    all_items.sort(
        key=lambda x: (
            STATUS_SORT_ORDER.get(x["status"], 99),
            -x["margin_at_risk"],
            -x["cash_tied_up"],
            x["product_id"],
        )
    )

    kpis = {
        "margin_at_risk": round(
            sum(i["margin_at_risk"] for i in all_items if i["status"] in ("Critical", "Reorder")),
            2,
        ),
        "cash_in_slow_dead": round(
            sum(i["cash_tied_up"] for i in all_items if i["status"] in ("Slow", "Dead")),
            2,
        ),
        "recommended_order_spend": round(
            sum(i["order_cost"] for i in all_items if i["status"] in ("Critical", "Reorder")),
            2,
        ),
        "critical_count": sum(1 for i in all_items if i["status"] == "Critical"),
        "reorder_count": sum(1 for i in all_items if i["status"] == "Reorder"),
        "slow_dead_count": sum(1 for i in all_items if i["status"] in ("Slow", "Dead")),
        "insufficient_data_count": sum(1 for i in all_items if not i["forecast_allowed"]),
        "total_products": len(all_items),
    }

    filtered = all_items
    if status_filter:
        filtered = [i for i in filtered if i["status"].lower() == status_filter.lower()]
    if search:
        q = search.strip().lower()
        filtered = [
            i
            for i in filtered
            if q in i["product_id"].lower()
            or q in i["product_name"].lower()
            or q in i["category"].lower()
        ]

    return {
        "dataset_id": ds_id,
        "dataset_name": ds["name"],
        "last_sales_date": ds["last_sales_date"],
        "stock_advice_disabled": not bool(ds["has_inventory"]),
        "kpis": kpis,
        "items": filtered,
    }


def query_product_detail(
    conn: sqlite3.Connection,
    product_id: str,
    horizon_days: int = 30,
    lang: str = "en",
) -> Optional[Dict[str, Any]]:
    """Fetch history, horizon forecast series, anomalies, and verified Why explanation."""
    actions = query_actions(conn)
    if not actions:
        return None
    item = next((i for i in actions["items"] if i["product_id"] == product_id), None)
    if not item:
        return None

    ds_id = actions["dataset_id"]
    last_sales_str = actions["last_sales_date"]
    last_sales_date = date.fromisoformat(last_sales_str) if last_sales_str else date.today()

    ctx = _prepare_sku_context(conn, ds_id)
    if not ctx or product_id not in ctx["dates_by_pid"]:
        return None

    dates = ctx["dates_by_pid"][product_id]
    raw_vals = ctx["raw_values_by_pid"][product_id]

    cached_fc = conn.execute(
        "SELECT * FROM forecasts WHERE dataset_id = ? AND product_id = ? AND horizon_days = ?",
        (ds_id, product_id, horizon_days),
    ).fetchone()

    if cached_fc is not None:
        total_forecast = cached_fc["total_forecast"]
        p10_total = cached_fc["p10_total"]
        p90_total = cached_fc["p90_total"]
        backtest_wape = cached_fc["backtest_wape"]
        baseline_wape = cached_fc["baseline_wape"]
        model_scores = json.loads(cached_fc["model_scores_json"] or "{}")
        daily_forecast = json.loads(cached_fc["daily_forecast_json"] or "[]")
        forecast_allowed = bool(cached_fc["forecast_allowed"])
        daily_demand = cached_fc["daily_demand"]
    else:
        # Fast path: only re-forecast all SKUs when LightGBM won or no cached 30d row exists
        base_fc = conn.execute(
            "SELECT winning_model FROM forecasts WHERE dataset_id = ? AND product_id = ? AND horizon_days = 30",
            (ds_id, product_id),
        ).fetchone()
        if base_fc is not None and base_fc["winning_model"] != "lightgbm":
            target_inputs = [s for s in ctx["sku_inputs"] if s.product_id == product_id]
        else:
            target_inputs = ctx["sku_inputs"]
        fc_map = run_competing_forecasts(target_inputs, horizon_days=horizon_days)
        fc = fc_map[product_id]
        total_forecast = fc.total_forecast
        p10_total = fc.p10_total
        p90_total = fc.p90_total
        backtest_wape = fc.backtest_wape
        baseline_wape = fc.baseline_wape
        model_scores = fc.model_scores
        daily_forecast = fc.daily_forecast
        forecast_allowed = fc.forecast_allowed
        daily_demand = fc.daily_demand

    anom_rows = conn.execute(
        "SELECT * FROM anomalies WHERE dataset_id = ? AND product_id = ? ORDER BY date ASC",
        (ds_id, product_id),
    ).fetchall()
    anom_by_date = {r["date"]: r["anomaly_type"] for r in anom_rows}
    anomalies_out = [
        {
            "date": r["date"],
            "anomaly_type": r["anomaly_type"],
            "robust_z": r["robust_z"],
            "pct_change": r["pct_change"],
            "details": json.loads(r["details_json"]),
        }
        for r in anom_rows
    ]

    # Plot actual raw series (so planted spikes remain clearly marked on the chart)
    tail_dates = dates[-90:]
    tail_vals = raw_vals[-90:]
    series: List[Dict[str, Any]] = []
    for d_obj, v in zip(tail_dates, tail_vals):
        d_iso = d_obj.isoformat()
        series.append(
            {
                "date": d_iso,
                "actual": round(float(v), 2),
                "forecast": None,
                "p10": None,
                "p90": None,
                "is_anomaly": d_iso in anom_by_date,
                "anomaly_type": anom_by_date.get(d_iso),
            }
        )

    if forecast_allowed and daily_demand is not None:
        if not daily_forecast or len(daily_forecast) != horizon_days:
            daily_forecast = [round(float(daily_demand), 2)] * horizon_days
        ratio_p10 = (p10_total / total_forecast) if (total_forecast and total_forecast > 0 and p10_total is not None) else 0.8
        ratio_p90 = (p90_total / total_forecast) if (total_forecast and total_forecast > 0 and p90_total is not None) else 1.2
        for step in range(1, horizon_days + 1):
            f_date = (last_sales_date + timedelta(days=step)).isoformat()
            yhat = max(0.0, float(daily_forecast[step - 1]))
            series.append(
                {
                    "date": f_date,
                    "actual": None,
                    "forecast": round(yhat, 2),
                    "p10": round(max(0.0, yhat * ratio_p10), 2),
                    "p90": round(max(yhat, yhat * ratio_p90), 2),
                    "is_anomaly": False,
                    "anomaly_type": None,
                }
            )

    pd_row = conn.execute(
        "SELECT facts_json FROM product_decisions WHERE dataset_id = ? AND product_id = ?",
        (ds_id, product_id),
    ).fetchone()
    facts = json.loads(pd_row["facts_json"]) if pd_row else {}

    # Optional LLM narrative wording verified strictly against facts JSON
    if facts and not item["stock_advice_disabled"] and item["forecast_allowed"]:
        exp_text, exp_source = generate_verified_explanation(
            facts,
            is_unknown_product=item["is_unknown_placeholder"],
            use_llm=True,
            lang=lang,
        )
        item["explanation_text"] = exp_text
        item["explanation_source"] = exp_source

    # Weekday pattern (Mon..Sun avg daily units) - suppress when under 14 days history (Honest data rule)
    weekday_pattern = []
    if len(dates) >= 14:
        wd_names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
        wd_vals: Dict[int, List[float]] = {i: [] for i in range(7)}
        for d_obj, v in zip(dates, raw_vals):
            wd_vals[d_obj.weekday()].append(float(v))
        overall_avg = float(sum(raw_vals) / max(1, len(raw_vals))) if len(raw_vals) else 0.0
        for wd_idx in range(7):
            pts = wd_vals[wd_idx]
            avg_u = (sum(pts) / len(pts)) if pts else 0.0
            vs_pct = round(((avg_u - overall_avg) / overall_avg) * 100.0, 1) if overall_avg > 0 else 0.0
            weekday_pattern.append(
                {"day": wd_names[wd_idx], "avg_units": round(avg_u, 2), "vs_avg_pct": vs_pct}
            )

    return {
        "item": item,
        "horizon_days": horizon_days,
        "total_forecast": total_forecast,
        "p10_total": p10_total,
        "p90_total": p90_total,
        "backtest_wape": backtest_wape,
        "baseline_wape": baseline_wape,
        "model_scores": model_scores,
        "anomalies": anomalies_out,
        "series": series,
        "weekday_pattern": weekday_pattern,
        "facts": facts,
    }


def query_horizon_forecasts(conn: sqlite3.Connection, horizon_days: int = 30) -> Optional[Dict[str, Any]]:
    """Compute horizon forecasts across all SKUs for GET /forecast?days=H."""
    ds_id = get_active_dataset_id(conn)
    if ds_id is None:
        return None
    ds = conn.execute("SELECT * FROM datasets WHERE id = ?", (ds_id,)).fetchone()
    if not ds or not ds["has_sales"]:
        return None

    ctx = _prepare_sku_context(conn, ds_id)
    if not ctx:
        return None

    if horizon_days == 30:
        cached = conn.execute(
            "SELECT * FROM forecasts WHERE dataset_id = ? AND horizon_days = 30",
            (ds_id,),
        ).fetchall()
        cached_by_pid = {r["product_id"]: r for r in cached}
        if len(cached_by_pid) == len(ctx["prod_by_pid"]):
            out_items = []
            for pid, prod in ctx["prod_by_pid"].items():
                r = cached_by_pid[pid]
                out_items.append(
                    {
                        "product_id": pid,
                        "product_name": prod["product_name"],
                        "category": prod["category"],
                        "winning_model": r["winning_model"],
                        "confidence": r["confidence"],
                        "forecast_allowed": bool(r["forecast_allowed"]),
                        "insufficient_reason": r["insufficient_reason"],
                        "history_days": int(r["history_days"]),
                        "daily_demand": r["daily_demand"],
                        "daily_error": r["daily_error"],
                        "total_forecast": r["total_forecast"],
                        "p10_total": r["p10_total"],
                        "p90_total": r["p90_total"],
                    }
                )
            return {"dataset_id": ds_id, "horizon_days": horizon_days, "items": out_items}

    fc_map = run_competing_forecasts(ctx["sku_inputs"], horizon_days=horizon_days)
    out_items = []
    for pid, prod in ctx["prod_by_pid"].items():
        fc = fc_map[pid]
        out_items.append(
            {
                "product_id": pid,
                "product_name": prod["product_name"],
                "category": prod["category"],
                "winning_model": fc.winning_model,
                "confidence": fc.confidence,
                "forecast_allowed": fc.forecast_allowed,
                "insufficient_reason": fc.insufficient_reason,
                "history_days": fc.history_days,
                "daily_demand": fc.daily_demand,
                "daily_error": fc.daily_error,
                "total_forecast": fc.total_forecast,
                "p10_total": fc.p10_total,
                "p90_total": fc.p90_total,
            }
        )

    return {"dataset_id": ds_id, "horizon_days": horizon_days, "items": out_items}
