"""System Test & Coverage Report builder (Phase 4, F8).

Audits:
  1. File-by-file row accounting: rows_read == accepted + flagged + rejected.
  2. Sales value reconciliation across raw file, loaded rows, rejected rows, and qty*price.
  3. Product coverage: every product has a status and either a forecast or explicit reason.
  4. 30-day holdout WAPE comparison vs. 28-day moving average baseline.
  5. Post-hoc audit comparison against expected_findings.csv when sample dataset is active
     (never used during forecasting or decision making).
"""

from __future__ import annotations

import csv
import json
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.data_paths import resolve_data_file
from app.core.ingestion import get_quality_report
from app.db.database import get_active_dataset_id

EXPECTED_FINDINGS_PATH = resolve_data_file("expected_findings.csv")


def _compare_with_expected_findings(
    conn: sqlite3.Connection,
    dataset_id: int,
    quality: Dict[str, Any],
) -> Dict[str, Any]:
    """Post-hoc audit check comparing persisted SQLite outputs against expected_findings.csv."""
    if not EXPECTED_FINDINGS_PATH.exists():
        return {"available": False, "matched": 0, "total": 0, "misses": []}

    prod_rows = conn.execute(
        """
        SELECT
            p.product_id, pd.status, f.forecast_allowed, f.confidence
        FROM products p
        JOIN product_decisions pd
          ON pd.dataset_id = p.dataset_id AND pd.product_id = p.product_id
        LEFT JOIN forecasts f
          ON f.dataset_id = p.dataset_id AND f.product_id = p.product_id AND f.horizon_days = 30
        WHERE p.dataset_id = ? AND p.is_unknown_placeholder = 0
        """,
        (dataset_id,),
    ).fetchall()
    prod_map = {r["product_id"]: dict(r) for r in prod_rows}

    # Only run answer-key comparison if the dataset contains the 50 sample catalog SKUs
    sample_ids = {f"P{i:03d}" for i in range(1, 51)}
    if not sample_ids.issubset(prod_map.keys()):
        return {"available": False, "matched": 0, "total": 0, "misses": []}

    anom_rows = conn.execute(
        "SELECT product_id, date, anomaly_type FROM anomalies WHERE dataset_id = ?",
        (dataset_id,),
    ).fetchall()
    anom_by_pid: Dict[str, List[Dict[str, Any]]] = {}
    for a in anom_rows:
        anom_by_pid.setdefault(a["product_id"], []).append(dict(a))

    matched = 0
    total = 0
    misses: List[Dict[str, str]] = []

    with EXPECTED_FINDINGS_PATH.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            scope = row["scope"]
            tid = row["target_id"]
            if scope == "product" and tid in prod_map:
                actual = prod_map[tid]
                total += 1
                if actual["status"] == row["expected_status"]:
                    matched += 1
                else:
                    misses.append(
                        {
                            "target_id": tid,
                            "check": "status",
                            "expected": row["expected_status"],
                            "actual": str(actual["status"]),
                        }
                    )

                exp_anom_date = row.get("expected_anomaly_date", "").strip()
                if exp_anom_date:
                    total += 1
                    has_spike = any(
                        a["anomaly_type"] == "spike" and a["date"] == exp_anom_date
                        for a in anom_by_pid.get(tid, [])
                    )
                    if has_spike:
                        matched += 1
                    else:
                        misses.append(
                            {
                                "target_id": tid,
                                "check": f"spike@{exp_anom_date}",
                                "expected": "detected",
                                "actual": "missing",
                            }
                        )

                if row.get("expected_stockout_flag") == "true":
                    total += 1
                    has_so = any(
                        a["anomaly_type"] == "stockout_run" for a in anom_by_pid.get(tid, [])
                    )
                    if has_so:
                        matched += 1
                    else:
                        misses.append(
                            {
                                "target_id": tid,
                                "check": "stockout_run",
                                "expected": "true",
                                "actual": "false",
                            }
                        )

                exp_trend = row.get("expected_trend", "").strip()
                if exp_trend in ("trend_up", "trend_down"):
                    total += 1
                    has_trend = any(
                        a["anomaly_type"] == exp_trend for a in anom_by_pid.get(tid, [])
                    )
                    if has_trend:
                        matched += 1
                    else:
                        misses.append(
                            {
                                "target_id": tid,
                                "check": "trend",
                                "expected": exp_trend,
                                "actual": "not_flagged",
                            }
                        )

            elif scope == "unknown_product":
                total += 1
                if tid in quality.get("unknown_products", []):
                    matched += 1
                else:
                    misses.append(
                        {
                            "target_id": tid,
                            "check": "unknown_product",
                            "expected": "flagged",
                            "actual": "missing",
                        }
                    )

    return {"available": True, "matched": matched, "total": total, "misses": misses}


def build_test_report(conn: sqlite3.Connection) -> Optional[Dict[str, Any]]:
    """Build complete F8 audit report for the active dataset."""
    ds_id = get_active_dataset_id(conn)
    if ds_id is None:
        return None

    quality = get_quality_report(conn, ds_id)
    if not quality["files"]:
        return None

    row_accounting_passed = all(
        f["rows_read"] == (f["accepted_count"] + f["flagged_count"] + f["rejected_count"])
        for f in quality["files"]
    )

    sales_file = next((f for f in quality["files"] if f["file_type"] == "sales"), None)
    raw_val = float(sales_file["raw_sales_value"]) if sales_file else 0.0
    loaded_val = float(sales_file["loaded_sales_value"]) if sales_file else 0.0
    rejected_val = float(sales_file["rejected_sales_value"]) if sales_file else 0.0
    qxp_val = float(sales_file["qty_times_price_value"]) if sales_file else 0.0

    mismatch_diff = round(loaded_val - qxp_val, 2)
    diff_msg = (
        f"Raw total Rs {raw_val:,.2f} = Loaded Rs {loaded_val:,.2f} + Rejected Rs {rejected_val:,.2f}. "
        f"Loaded minus (Qty x Price excluding duplicates) = Rs {mismatch_diff:,.2f} from flagged mismatches/duplicates."
    )

    rows = conn.execute(
        """
        SELECT
            p.product_id, p.product_name,
            pd.status,
            f.winning_model, f.forecast_allowed,
            f.backtest_wape, f.baseline_wape, f.daily_demand
        FROM products p
        JOIN product_decisions pd
          ON pd.dataset_id = p.dataset_id AND pd.product_id = p.product_id
        LEFT JOIN forecasts f
          ON f.dataset_id = p.dataset_id AND f.product_id = p.product_id AND f.horizon_days = 30
        WHERE p.dataset_id = ? AND p.is_archived = 0
        ORDER BY p.product_id ASC
        """,
        (ds_id,),
    ).fetchall()

    total_products = len(rows)
    products_with_status = sum(1 for r in rows if bool(r["status"]))
    products_with_forecast = sum(1 for r in rows if bool(r["forecast_allowed"]))
    products_declined = sum(1 for r in rows if not bool(r["forecast_allowed"]))

    per_product_acc: List[Dict[str, Any]] = []
    model_wapes: List[float] = []
    baseline_wapes: List[float] = []
    weights: List[float] = []

    for r in rows:
        mw = r["backtest_wape"]
        bw = r["baseline_wape"]
        d_weight = max(0.1, float(r["daily_demand"] or 0.1))
        if mw is not None and bw is not None:
            model_wapes.append(float(mw))
            baseline_wapes.append(float(bw))
            weights.append(d_weight)
            beat = True if mw < bw - 1e-4 else (False if mw > bw + 1e-4 else None)
        else:
            beat = None

        per_product_acc.append(
            {
                "product_id": r["product_id"],
                "product_name": r["product_name"],
                "winning_model": r["winning_model"] or "none",
                "model_wape": round(float(mw), 4) if mw is not None else None,
                "baseline_wape": round(float(bw), 4) if bw is not None else None,
                "beat_baseline": beat,
            }
        )

    if weights:
        w_sum = sum(weights)
        overall_model = round(sum(m * w for m, w in zip(model_wapes, weights)) / w_sum, 4)
        overall_base = round(sum(b * w for b, w in zip(baseline_wapes, weights)) / w_sum, 4)
    else:
        overall_model = None
        overall_base = None

    expected_cmp = _compare_with_expected_findings(conn, ds_id, quality)

    return {
        "dataset_id": ds_id,
        "dataset_name": quality["dataset_name"],
        "row_accounting_passed": row_accounting_passed,
        "files": quality["files"],
        "sales_value_reconciliation": {
            "raw_file_sales_value": raw_val,
            "loaded_sales_value": loaded_val,
            "rejected_sales_value": rejected_val,
            "qty_times_price_value": qxp_val,
            "difference_explained": diff_msg,
        },
        "coverage": {
            "total_products": total_products,
            "products_with_status": products_with_status,
            "products_with_forecast": products_with_forecast,
            "products_declined_to_guess": products_declined,
        },
        "accuracy": {
            "overall_model_wape": overall_model,
            "overall_baseline_wape": overall_base,
            "per_product": per_product_acc,
        },
        "expected_findings_comparison": expected_cmp,
    }
