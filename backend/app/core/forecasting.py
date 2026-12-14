"""Multi-model demand forecasting engine with rolling backtest model selection.

Models:
  1. 28-day moving average (baseline and 14-59d low-confidence fallback)
  2. Holt-Winters exponential smoothing (statsmodels, weekly seasonal=7)
  3. Global pooled LightGBM across products (>= 90d history, lags + calendar + festival + price)
  4. Croston SBA method (intermittent demand)

Non-Negotiable Rule 3:
  - Under 14 days of history: no forecast ("not enough data").
  - 14 to 59 days of history: 28-day moving average marked low confidence.
"""

from __future__ import annotations

import math
import warnings
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Dict, List, Optional, Tuple

import lightgbm as lgb
import numpy as np
from statsmodels.tsa.holtwinters import ExponentialSmoothing

from app.core.festivals import is_festival_date


@dataclass
class SkuSeriesInput:
    product_id: str
    category: str
    selling_price: float
    dates: List[date]
    cleaned_values: np.ndarray
    censored_mask: np.ndarray


@dataclass
class ForecastResult:
    product_id: str
    horizon_days: int
    winning_model: str
    confidence: str  # 'high' | 'medium' | 'low' | 'none'
    forecast_allowed: bool
    insufficient_reason: Optional[str]
    history_days: int
    daily_demand: Optional[float]
    daily_error: Optional[float]
    total_forecast: Optional[float]
    p10_total: Optional[float]
    p90_total: Optional[float]
    backtest_wape: Optional[float]
    baseline_wape: Optional[float]
    model_scores: Dict[str, float]
    daily_forecast: List[float]


def build_daily_series(
    daily_map: Dict[date, float],
    start_date: date,
    end_date: date,
) -> Tuple[List[date], np.ndarray]:
    """Zero-fill calendar days from start_date through end_date inclusive."""
    total_days = max(1, (end_date - start_date).days + 1)
    dates = [start_date + timedelta(days=i) for i in range(total_days)]
    values = np.array([max(0.0, float(daily_map.get(d, 0.0))) for d in dates], dtype=float)
    return dates, values


def compute_wape(actuals: np.ndarray, preds: np.ndarray) -> Optional[float]:
    """Weighted Absolute Percentage Error: sum(|y - yhat|) / sum(|y|)."""
    denom = float(np.sum(np.abs(actuals)))
    if denom <= 1e-9:
        return None
    return float(np.sum(np.abs(actuals - preds)) / denom)


def _impute_censored_for_fit(values: np.ndarray, censored: np.ndarray) -> np.ndarray:
    """Replace confirmed stockout zero-run days with pre-stockout trailing mean so demand is preserved."""
    if not np.any(censored):
        return values
    out = values.copy()
    valid_vals = values[~censored]
    fallback = float(np.mean(valid_vals[-28:])) if len(valid_vals) > 0 else 0.0
    last_good = fallback
    for i in range(len(out)):
        if censored[i]:
            pre = out[max(0, i - 28) : i]
            pre_valid = pre[~censored[max(0, i - 28) : i]]
            last_good = float(np.mean(pre_valid)) if len(pre_valid) > 0 else last_good
            out[i] = last_good
        else:
            last_good = out[i]
    return out


def _predict_ma28(train_vals: np.ndarray, horizon: int, window: int = 28) -> np.ndarray:
    d = float(np.mean(train_vals[-min(window, len(train_vals)) :])) if len(train_vals) > 0 else 0.0
    return np.full(horizon, max(0.0, d), dtype=float)


def _predict_croston_sba(train_vals: np.ndarray, horizon: int, alpha: float = 0.15) -> np.ndarray:
    """Syntetos-Boylan Approximation for intermittent demand."""
    pos_idx = np.where(train_vals > 0)[0]
    if len(pos_idx) == 0:
        return np.zeros(horizon, dtype=float)
    if len(pos_idx) == 1:
        rate = float(train_vals[pos_idx[0]]) / max(1, len(train_vals))
        return np.full(horizon, max(0.0, rate), dtype=float)

    z = float(train_vals[pos_idx[0]])
    p = float(pos_idx[0] + 1)
    q = 1
    for i in range(pos_idx[0] + 1, len(train_vals)):
        if train_vals[i] > 0:
            z = alpha * float(train_vals[i]) + (1.0 - alpha) * z
            p = alpha * float(q) + (1.0 - alpha) * p
            q = 1
        else:
            q += 1
    rate = (1.0 - alpha / 2.0) * (z / max(1.0, p))
    return np.full(horizon, max(0.0, rate), dtype=float)


def _predict_holt_winters(train_vals: np.ndarray, horizon: int) -> Optional[np.ndarray]:
    """Weekly seasonal Holt-Winters forecast with safe convergence fallback."""
    if len(train_vals) < 28 or float(np.std(train_vals)) < 1e-6:
        return None
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for trend_opt, damped in [("add", True), (None, False)]:
            try:
                model = ExponentialSmoothing(
                    train_vals,
                    trend=trend_opt,
                    damped_trend=damped if trend_opt else False,
                    seasonal="add",
                    seasonal_periods=7,
                    initialization_method="estimated",
                )
                fit = model.fit(optimized=True, remove_bias=False)
                fc = np.asarray(fit.forecast(horizon), dtype=float)
                if np.all(np.isfinite(fc)):
                    return np.maximum(0.0, fc)
            except Exception:
                continue
    return None


def _build_lgb_row_features(
    history_buf: List[float],
    t_idx: int,
    d_obj: date,
    selling_price: float,
    cat_code: int,
    sku_code: int,
    sku_mean: float,
) -> List[float]:
    lag_1 = history_buf[t_idx - 1]
    lag_7 = history_buf[t_idx - 7] if t_idx >= 7 else lag_1
    lag_14 = history_buf[t_idx - 14] if t_idx >= 14 else lag_7
    r7 = float(np.mean(history_buf[max(0, t_idx - 7) : t_idx]))
    r28_slice = history_buf[max(0, t_idx - 28) : t_idx]
    r28 = float(np.mean(r28_slice))
    s28 = float(np.std(r28_slice)) if len(r28_slice) > 1 else 0.0
    doy = d_obj.timetuple().tm_yday
    wd = d_obj.weekday()
    return [
        lag_1,
        lag_7,
        lag_14,
        r7,
        r28,
        s28,
        float(wd),
        float(d_obj.month),
        math.sin(2.0 * math.pi * doy / 365.0),
        math.cos(2.0 * math.pi * doy / 365.0),
        1.0 if wd in (4, 5, 6) else 0.0,
        1.0 if is_festival_date(d_obj) else 0.0,
        float(selling_price),
        float(cat_code),
        float(sku_code),
        float(sku_mean),
    ]


def _fit_and_predict_global_lgbm(
    sku_inputs: List[SkuSeriesInput],
    eval_horizon: int,
    is_backtest: bool,
) -> Dict[str, np.ndarray]:
    """Train one pooled LightGBM model across >=90d SKUs and predict recursively."""
    eligible = [s for s in sku_inputs if len(s.cleaned_values) >= (90 + (eval_horizon if is_backtest else 0))]
    if not eligible:
        return {}

    categories = sorted({s.category for s in eligible})
    cat_map = {c: i for i, c in enumerate(categories)}
    sku_map = {s.product_id: i for i, s in enumerate(eligible)}

    X_rows: List[List[float]] = []
    y_rows: List[float] = []
    imputed_by_pid: Dict[str, np.ndarray] = {}
    sku_means: Dict[str, float] = {}

    for s in eligible:
        full_series = _impute_censored_for_fit(s.cleaned_values, s.censored_mask)
        cutoff_len = len(full_series) - eval_horizon if is_backtest else len(full_series)
        train_vals = full_series[:cutoff_len]
        imputed_by_pid[s.product_id] = train_vals
        sku_mean = float(np.mean(train_vals)) if len(train_vals) > 0 else 0.0
        sku_means[s.product_id] = sku_mean
        buf = train_vals.tolist()
        cat_code = cat_map[s.category]
        sku_code = sku_map[s.product_id]

        for t in range(28, len(train_vals)):
            X_rows.append(
                _build_lgb_row_features(
                    buf, t, s.dates[t], s.selling_price, cat_code, sku_code, sku_mean
                )
            )
            y_rows.append(float(train_vals[t]))

    if len(X_rows) < 60:
        return {}

    X_arr = np.asarray(X_rows, dtype=np.float32)
    y_arr = np.asarray(y_rows, dtype=np.float32)
    model = lgb.LGBMRegressor(
        n_estimators=120,
        learning_rate=0.06,
        num_leaves=31,
        min_child_samples=20,
        subsample=0.9,
        colsample_bytree=0.9,
        random_state=42,
        n_jobs=-1,
        verbose=-1,
    )
    model.fit(X_arr, y_arr)

    preds_by_pid: Dict[str, np.ndarray] = {}
    for s in eligible:
        train_vals = imputed_by_pid[s.product_id]
        buf = train_vals.tolist()
        cat_code = cat_map[s.category]
        sku_code = sku_map[s.product_id]
        sku_mean = sku_means[s.product_id]

        start_future = (
            s.dates[len(train_vals)]
            if is_backtest
            else s.dates[-1] + timedelta(days=1)
        )
        sku_preds: List[float] = []
        for step in range(eval_horizon):
            d_obj = start_future + timedelta(days=step)
            feat = _build_lgb_row_features(
                buf, len(buf), d_obj, s.selling_price, cat_code, sku_code, sku_mean
            )
            yhat = max(0.0, float(model.predict(np.asarray([feat], dtype=np.float32))[0]))
            sku_preds.append(yhat)
            buf.append(yhat)
        preds_by_pid[s.product_id] = np.asarray(sku_preds, dtype=float)

    return preds_by_pid


def moving_average_forecast(
    product_id: str,
    values: np.ndarray,
    horizon_days: int = 30,
    window_days: int = 28,
) -> ForecastResult:
    """Single-SKU moving average forecast (baseline and <60d fallback)."""
    history_days = int(len(values))

    if history_days < 14:
        return ForecastResult(
            product_id=product_id,
            horizon_days=horizon_days,
            winning_model="none",
            confidence="none",
            forecast_allowed=False,
            insufficient_reason=f"Not enough data ({history_days} days of history; minimum 14 required).",
            history_days=history_days,
            daily_demand=None,
            daily_error=None,
            total_forecast=None,
            p10_total=None,
            p90_total=None,
            backtest_wape=None,
            baseline_wape=None,
            model_scores={},
            daily_forecast=[],
        )

    eff_window = min(window_days, history_days)
    recent = values[-eff_window:]
    daily_demand = max(0.0, float(np.mean(recent)))

    daily_errors: List[float] = []
    if history_days >= 15:
        start_idx = min(eff_window, history_days - 1)
        for t in range(max(7, start_idx), history_days):
            lookback = values[max(0, t - window_days) : t]
            pred_t = float(np.mean(lookback)) if len(lookback) > 0 else daily_demand
            daily_errors.append(float(values[t] - pred_t))

    if len(daily_errors) >= 5:
        daily_error = float(np.std(daily_errors, ddof=1))
    elif len(recent) >= 2:
        daily_error = float(np.std(recent, ddof=1))
    else:
        daily_error = 0.0

    total_forecast = max(0.0, daily_demand * horizon_days)
    horizon_errors: List[float] = []
    if history_days >= window_days + horizon_days + 5:
        for t in range(window_days, history_days - horizon_days + 1):
            pred_d = float(np.mean(values[t - window_days : t]))
            actual_h = float(np.sum(values[t : t + horizon_days]))
            horizon_errors.append(actual_h - pred_d * horizon_days)

    if len(horizon_errors) >= 5:
        err_arr = np.array(horizon_errors, dtype=float)
        p10_err = float(np.percentile(err_arr, 10))
        p90_err = float(np.percentile(err_arr, 90))
    elif len(daily_errors) >= 5:
        d_arr = np.array(daily_errors, dtype=float)
        scale = float(np.sqrt(horizon_days))
        p10_err = float(np.percentile(d_arr, 10)) * scale
        p90_err = float(np.percentile(d_arr, 90)) * scale
    else:
        scale = float(np.sqrt(horizon_days))
        p10_err = -1.28 * daily_error * scale
        p90_err = 1.28 * daily_error * scale

    p10_total = max(0.0, total_forecast + p10_err)
    p90_total = max(p10_total, total_forecast + p90_err)

    backtest_wape: Optional[float] = None
    if history_days >= 45:
        eval_days = min(30, history_days - 14)
        split = history_days - eval_days
        eval_preds = [
            float(np.mean(values[max(0, t - window_days) : t]))
            for t in range(split, history_days)
        ]
        backtest_wape = compute_wape(values[split:], np.array(eval_preds, dtype=float))

    if history_days < 60:
        confidence = "low"
    else:
        non_zero_ratio = float(np.mean(values[-min(90, history_days) :] > 0))
        confidence = "medium" if non_zero_ratio < 0.35 else "high"

    scores = {"moving_average": round(backtest_wape, 4)} if backtest_wape is not None else {}

    return ForecastResult(
        product_id=product_id,
        horizon_days=horizon_days,
        winning_model="moving_average",
        confidence=confidence,
        forecast_allowed=True,
        insufficient_reason=None,
        history_days=history_days,
        daily_demand=round(daily_demand, 4),
        daily_error=round(daily_error, 4),
        total_forecast=round(total_forecast, 2),
        p10_total=round(p10_total, 2),
        p90_total=round(p90_total, 2),
        backtest_wape=round(backtest_wape, 4) if backtest_wape is not None else None,
        baseline_wape=round(backtest_wape, 4) if backtest_wape is not None else None,
        model_scores=scores,
        daily_forecast=[round(daily_demand, 4)] * horizon_days,
    )


def run_competing_forecasts(
    sku_inputs: List[SkuSeriesInput],
    horizon_days: int = 30,
    backtest_days: int = 30,
) -> Dict[str, ForecastResult]:
    """Run rolling 30-day model tournament across MA-28, Holt-Winters, LightGBM, and Croston."""
    # Train LightGBM once globally for backtest and once for future forecast
    lgb_bt_preds = _fit_and_predict_global_lgbm(sku_inputs, eval_horizon=backtest_days, is_backtest=True)
    lgb_fut_preds = _fit_and_predict_global_lgbm(sku_inputs, eval_horizon=horizon_days, is_backtest=False)

    results: Dict[str, ForecastResult] = {}

    for s in sku_inputs:
        pid = s.product_id
        n = len(s.cleaned_values)
        imputed_full = _impute_censored_for_fit(s.cleaned_values, s.censored_mask)

        # Short history (<60d): baseline MA-28 or no forecast (<14d)
        if n < 60:
            results[pid] = moving_average_forecast(pid, imputed_full, horizon_days=horizon_days)
            continue

        # Rolling 30-day holdout backtest (train strictly on [:split])
        eval_len = min(backtest_days, n - 30)
        split = n - eval_len
        train_vals = imputed_full[:split]
        holdout_actuals = s.cleaned_values[split:]
        holdout_mask = ~s.censored_mask[split:]

        # Evaluate only on uncensored days if stockout occurred in holdout
        eval_actuals = holdout_actuals[holdout_mask] if np.any(holdout_mask) else holdout_actuals

        # Dead/zero holdout check
        if float(np.sum(eval_actuals)) <= 1e-9:
            ma_res = moving_average_forecast(pid, imputed_full, horizon_days=horizon_days)
            results[pid] = ma_res
            continue

        candidate_wapes: Dict[str, float] = {}
        candidate_residuals: Dict[str, np.ndarray] = {}

        # 1. 28-day moving average
        ma_bt = _predict_ma28(train_vals, eval_len)
        ma_bt_eval = ma_bt[holdout_mask] if np.any(holdout_mask) else ma_bt
        ma_wape = compute_wape(eval_actuals, ma_bt_eval)
        if ma_wape is not None:
            candidate_wapes["moving_average"] = round(ma_wape, 4)
            candidate_residuals["moving_average"] = eval_actuals - ma_bt_eval

        # 2. Croston SBA (for intermittent products)
        active_ratio = float(np.mean(train_vals > 0))
        if active_ratio < 0.65:
            cr_bt = _predict_croston_sba(train_vals, eval_len)
            cr_bt_eval = cr_bt[holdout_mask] if np.any(holdout_mask) else cr_bt
            cr_wape = compute_wape(eval_actuals, cr_bt_eval)
            if cr_wape is not None:
                candidate_wapes["croston"] = round(cr_wape, 4)
                candidate_residuals["croston"] = eval_actuals - cr_bt_eval

        # 3. Holt-Winters (seasonal=7)
        if active_ratio >= 0.30:
            hw_bt = _predict_holt_winters(train_vals, eval_len)
            if hw_bt is not None:
                hw_bt_eval = hw_bt[holdout_mask] if np.any(holdout_mask) else hw_bt
                hw_wape = compute_wape(eval_actuals, hw_bt_eval)
                if hw_wape is not None:
                    candidate_wapes["holt_winters"] = round(hw_wape, 4)
                    candidate_residuals["holt_winters"] = eval_actuals - hw_bt_eval

        # 4. Global LightGBM (>=90d)
        if pid in lgb_bt_preds and len(lgb_bt_preds[pid]) == eval_len:
            lgb_bt = lgb_bt_preds[pid]
            lgb_bt_eval = lgb_bt[holdout_mask] if np.any(holdout_mask) else lgb_bt
            lgb_wape = compute_wape(eval_actuals, lgb_bt_eval)
            if lgb_wape is not None:
                candidate_wapes["lightgbm"] = round(lgb_wape, 4)
                candidate_residuals["lightgbm"] = eval_actuals - lgb_bt_eval

        if not candidate_wapes:
            results[pid] = moving_average_forecast(pid, imputed_full, horizon_days=horizon_days)
            continue

        # Select model with lowest backtest WAPE
        winning_model = min(candidate_wapes.items(), key=lambda kv: kv[1])[0]

        # Generate future forecast using the winning model fit on full history
        fut_traj: Optional[np.ndarray] = None
        if winning_model == "lightgbm" and pid in lgb_fut_preds:
            fut_traj = lgb_fut_preds[pid]
        elif winning_model == "holt_winters":
            fut_traj = _predict_holt_winters(imputed_full, horizon_days)
        elif winning_model == "croston":
            fut_traj = _predict_croston_sba(imputed_full, horizon_days)

        if fut_traj is None:
            winning_model = "moving_average"
            fut_traj = _predict_ma28(imputed_full, horizon_days)

        fut_traj = np.maximum(0.0, fut_traj)
        total_forecast = float(np.sum(fut_traj))
        daily_demand = total_forecast / max(1, horizon_days)

        resids = candidate_residuals.get(winning_model, candidate_residuals.get("moving_average"))
        if resids is not None and len(resids) >= 5:
            daily_error = float(np.std(resids, ddof=1))
            scale = float(np.sqrt(horizon_days))
            p10_err = float(np.percentile(resids, 10)) * scale
            p90_err = float(np.percentile(resids, 90)) * scale
        else:
            daily_error = float(np.std(imputed_full[-28:], ddof=1))
            scale = float(np.sqrt(horizon_days))
            p10_err = -1.28 * daily_error * scale
            p90_err = 1.28 * daily_error * scale

        p10_total = max(0.0, total_forecast + p10_err)
        p90_total = max(p10_total, total_forecast + p90_err)
        confidence = "medium" if active_ratio < 0.35 else "high"

        results[pid] = ForecastResult(
            product_id=pid,
            horizon_days=horizon_days,
            winning_model=winning_model,
            confidence=confidence,
            forecast_allowed=True,
            insufficient_reason=None,
            history_days=n,
            daily_demand=round(daily_demand, 4),
            daily_error=round(daily_error, 4),
            total_forecast=round(total_forecast, 2),
            p10_total=round(p10_total, 2),
            p90_total=round(p90_total, 2),
            backtest_wape=candidate_wapes.get(winning_model),
            baseline_wape=candidate_wapes.get("moving_average"),
            model_scores=candidate_wapes,
            daily_forecast=[round(float(x), 4) for x in fut_traj],
        )

    return results
