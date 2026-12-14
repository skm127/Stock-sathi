"""Anomaly detection, stockout zero-run censoring, and 28-day trend analysis.

PRD Rules:
  - Day flagged when robust z-score (median & MAD after removing weekday effect) > 3.5.
  - Trend change flagged when last 28 days differ from previous 28 days by > 30%.
  - Sudden bulk sales flagged and prevented from inflating forecasts.
  - Long zero run on a fast seller flagged as possible stockout, not low demand.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from app.core.festivals import festival_name_for_date


@dataclass
class AnomalyDetectionOutput:
    anomalies: List[Dict[str, Any]]
    cleaned_values: np.ndarray
    censored_mask: np.ndarray  # True on stockout zero-run days excluded from demand estimation
    trend_direction: str  # 'trend_up' | 'trend_down' | 'stable'
    trend_pct_change: float
    has_stockout_flag: bool


def detect_anomalies_and_clean(
    dates: List[date],
    raw_values: np.ndarray,
    current_stock: Optional[float] = None,
) -> AnomalyDetectionOutput:
    """Detect weekday-adjusted MAD spikes, stockout zero runs, and 28d trend shifts."""
    n = len(raw_values)
    cleaned = np.array(raw_values, dtype=float).copy()
    censored = np.zeros(n, dtype=bool)
    anomalies: List[Dict[str, Any]] = []

    if n == 0:
        return AnomalyDetectionOutput(
            anomalies=[],
            cleaned_values=cleaned,
            censored_mask=censored,
            trend_direction="stable",
            trend_pct_change=0.0,
            has_stockout_flag=False,
        )

    active_ratio = float(np.mean(raw_values > 0))
    weekdays = np.array([d.weekday() for d in dates], dtype=int)

    # Compute weekday medians for deseasonalization (avoid dividing by zero)
    global_med = float(np.median(raw_values))
    wd_med: Dict[int, float] = {}
    for wd in range(7):
        sub = raw_values[weekdays == wd]
        wd_med[wd] = float(np.median(sub)) if len(sub) > 0 else global_med

    base_med = max(global_med, 1.0)
    wd_factor = {
        wd: max(0.4, (wd_med[wd] / base_med) if global_med > 0 else 1.0)
        for wd in range(7)
    }
    deseason = np.array([float(v) / wd_factor[int(wd)] for v, wd in zip(raw_values, weekdays)], dtype=float)
    global_mad = float(np.median(np.abs(deseason - float(np.median(deseason))))) * 1.4826
    pos_vals = raw_values[raw_values > 0]
    pos_p90 = float(np.percentile(pos_vals, 90)) if len(pos_vals) >= 5 else global_med

    # 1. Spike detection via local-window robust z-score (> 3.5) after removing weekday effect.
    # Using a local surrounding window prevents sustained rising/seasonal trends from flagging as spikes.
    if n >= 21 and active_ratio >= 0.35:
        for idx, (d_obj, val) in enumerate(zip(dates, raw_values)):
            lo = max(0, idx - 28)
            hi = min(n, idx + 15)
            neigh = np.concatenate([deseason[lo:idx], deseason[idx + 1 : hi]])
            if len(neigh) < 10:
                continue
            loc_med = float(np.median(neigh))
            loc_mad = float(np.median(np.abs(neigh - loc_med))) * 1.4826
            scale = max(loc_mad, 0.5 * global_mad, 0.25 * max(loc_med, 1.0), 1.0)
            z = (float(deseason[idx]) - loc_med) / scale
            wd_expected = loc_med * wd_factor[d_obj.weekday()]

            if z > 3.5 and float(val) > max(wd_expected * 2.2, pos_p90 * 1.15, 8.0):
                fest = festival_name_for_date(d_obj)
                if fest is not None:
                    anomalies.append(
                        {
                            "date": d_obj.isoformat(),
                            "anomaly_type": "festival_spike",
                            "robust_z": round(z, 2),
                            "pct_change": None,
                            "details": {"festival": fest, "observed": float(val), "expected": round(wd_expected, 2)},
                        }
                    )
                else:
                    anomalies.append(
                        {
                            "date": d_obj.isoformat(),
                            "anomaly_type": "spike",
                            "robust_z": round(z, 2),
                            "pct_change": None,
                            "details": {
                                "observed": float(val),
                                "weekday_expected": round(wd_expected, 2),
                                "replaced_with": round(wd_expected, 2),
                            },
                        }
                    )
                    cleaned[idx] = wd_expected

    # 2. Long zero run on a fast seller -> flag possible stockout, not low demand
    has_stockout_flag = False
    if n >= 35:
        zero_runs: List[Tuple[int, int]] = []
        run_start: Optional[int] = None
        for idx, val in enumerate(raw_values):
            if val <= 0:
                if run_start is None:
                    run_start = idx
            else:
                if run_start is not None:
                    zero_runs.append((run_start, idx - 1))
                    run_start = None
        if run_start is not None:
            zero_runs.append((run_start, n - 1))

        for start_i, end_i in zero_runs:
            run_len = end_i - start_i + 1
            is_trailing = end_i == n - 1
            # Do not classify 30+ day trailing dead/slow inactivity as a stockout unless stock==0 & <30d
            if is_trailing and run_len >= 30:
                continue
            if run_len >= 7 and start_i >= 21:
                prior_window = cleaned[max(0, start_i - 28) : start_i]
                prior_avg = float(np.mean(prior_window)) if len(prior_window) > 0 else 0.0
                if prior_avg >= 3.0 and (not is_trailing or current_stock is None or current_stock <= 0):
                    has_stockout_flag = True
                    censored[start_i : end_i + 1] = True
                    anomalies.append(
                        {
                            "date": dates[start_i].isoformat(),
                            "anomaly_type": "stockout_run",
                            "robust_z": None,
                            "pct_change": None,
                            "details": {
                                "start_date": dates[start_i].isoformat(),
                                "end_date": dates[end_i].isoformat(),
                                "zero_days": run_len,
                                "prior_daily_avg": round(prior_avg, 2),
                            },
                        }
                    )

    # 3. Trend change (> 30% between last 28d and previous 28d on despiked, uncensored signal)
    trend_direction = "stable"
    trend_pct = 0.0
    if n >= 56:
        # Exclude censored stockout days when evaluating underlying demand trend
        last_slice_mask = ~censored[-28:]
        prev_slice_mask = ~censored[-56:-28]
        last_vals = cleaned[-28:][last_slice_mask]
        prev_vals = cleaned[-56:-28][prev_slice_mask]
        if len(last_vals) >= 10 and len(prev_vals) >= 14:
            last_mean = float(np.mean(last_vals))
            prev_mean = float(np.mean(prev_vals))
            # Guard against tiny intermittent denominators (< ~1/day)
            if prev_mean * 28.0 >= 30.0:
                trend_pct = round(((last_mean - prev_mean) / prev_mean) * 100.0, 2)
                if trend_pct > 30.0:
                    trend_direction = "trend_up"
                    anomalies.append(
                        {
                            "date": dates[-1].isoformat(),
                            "anomaly_type": "trend_up",
                            "robust_z": None,
                            "pct_change": trend_pct,
                            "details": {
                                "last_28_daily_avg": round(last_mean, 2),
                                "prev_28_daily_avg": round(prev_mean, 2),
                            },
                        }
                    )
                elif trend_pct < -30.0:
                    trend_direction = "trend_down"
                    anomalies.append(
                        {
                            "date": dates[-1].isoformat(),
                            "anomaly_type": "trend_down",
                            "robust_z": None,
                            "pct_change": trend_pct,
                            "details": {
                                "last_28_daily_avg": round(last_mean, 2),
                                "prev_28_daily_avg": round(prev_mean, 2),
                            },
                        }
                    )

    return AnomalyDetectionOutput(
        anomalies=anomalies,
        cleaned_values=cleaned,
        censored_mask=censored,
        trend_direction=trend_direction,
        trend_pct_change=trend_pct,
        has_stockout_flag=has_stockout_flag,
    )
