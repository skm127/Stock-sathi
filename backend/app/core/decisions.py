"""Deterministic inventory decision rules, reorder formulas, and priority ranking.

Exact formulas (Prompt & PRD):
  R = 7 (review period days), z = 1.65 (~95% service level)
  Reorder point  = d * L + z * s * sqrt(L)
  Order quantity = d * (L + R) + z * s * sqrt(L + R) - stock - on_order
                   (rounded up to pack_size, never below 0)

Status priority (first match wins):
  Dead -> Slow -> Critical -> Reorder -> Healthy
  (Plus explicit incomplete-data states: Forecast Only, Needs Stock Count, Insufficient Data.)
  Never recommend ordering Dead or Slow items.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any, Dict, Optional

REVIEW_PERIOD_DAYS = 7
SERVICE_Z = 1.65


@dataclass
class DecisionResult:
    product_id: str
    status: str
    days_of_cover: Optional[float]
    reorder_point: Optional[float]
    raw_order_qty: Optional[float]
    recommended_order_qty: int
    order_cost: float
    order_by_date: Optional[str]
    margin_per_unit: float
    margin_at_risk: float
    cash_tied_up: float
    days_since_last_sale: Optional[int]
    stock_advice_disabled: bool
    facts: Dict[str, Any]
    explanation_text: str


def compute_reorder_point(daily_demand: float, daily_error: float, lead_time_days: int) -> float:
    """Compute Reorder Point = d*L + z*s*sqrt(L)."""
    l_val = max(1, int(lead_time_days))
    return max(0.0, daily_demand * l_val + SERVICE_Z * daily_error * math.sqrt(l_val))


def compute_order_quantity(
    daily_demand: float,
    daily_error: float,
    lead_time_days: int,
    current_stock: float,
    on_order_qty: int = 0,
    pack_size: int = 1,
    review_period_days: int = REVIEW_PERIOD_DAYS,
) -> tuple[float, int]:
    """Compute raw order quantity and pack-rounded non-negative integer order quantity."""
    l_val = max(1, int(lead_time_days))
    horizon = l_val + review_period_days
    target_stock = daily_demand * horizon + SERVICE_Z * daily_error * math.sqrt(horizon)
    raw_qty = max(0.0, target_stock - current_stock - max(0, on_order_qty))
    if raw_qty <= 0.0:
        return 0.0, 0
    ps = max(1, int(pack_size))
    rounded_qty = int(math.ceil(raw_qty / ps) * ps)
    return round(raw_qty, 2), rounded_qty


def evaluate_product_decision(
    *,
    product_id: str,
    product_name: str,
    reference_date: date,
    daily_demand: Optional[float],
    daily_error: Optional[float],
    forecast_allowed: bool,
    confidence: str,
    insufficient_reason: Optional[str],
    days_since_last_sale: Optional[int],
    selling_price: float,
    pack_size: int,
    has_inventory_data: bool,
    current_stock: Optional[float],
    reorder_level: float,
    unit_cost: float,
    lead_time_days: int,
    lead_time_assumed: bool,
    on_order_qty: int,
    is_unknown_product: bool = False,
    shelf_life_days: Optional[int] = None,
    expiry_date: Optional[str] = None,
) -> DecisionResult:
    """Apply exact PRD & Prompt rules to classify status and compute order advice."""
    margin_per_unit = round(max(0.0, selling_price - unit_cost), 2) if unit_cost > 0 else 0.0

    # Guard 1: Sales-only mode or missing inventory snapshot for SKU
    if not has_inventory_data or current_stock is None:
        if is_unknown_product:
            reason = (
                f"{product_id} appeared in sales without matching catalog or inventory details; "
                "please add product details."
            )
        elif not has_inventory_data:
            reason = "Inventory file not uploaded; stock advice is disabled."
        else:
            reason = "Stock quantity is blank; forecast generated without shortage claims."
        facts = {
            "product_id": product_id,
            "product_name": product_name,
            "status": "Forecast Only" if forecast_allowed else "Insufficient Data",
            "daily_demand": round(daily_demand, 2) if daily_demand is not None else None,
            "daily_error": round(daily_error, 2) if daily_error is not None else None,
            "confidence": confidence,
        }
        return DecisionResult(
            product_id=product_id,
            status="Forecast Only" if forecast_allowed else "Insufficient Data",
            days_of_cover=None,
            reorder_point=None,
            raw_order_qty=None,
            recommended_order_qty=0,
            order_cost=0.0,
            order_by_date=None,
            margin_per_unit=margin_per_unit,
            margin_at_risk=0.0,
            cash_tied_up=0.0,
            days_since_last_sale=days_since_last_sale,
            stock_advice_disabled=True,
            facts=facts,
            explanation_text=insufficient_reason if not forecast_allowed and insufficient_reason else reason,
        )

    # Guard 2: Negative stock needs physical stock count
    if current_stock < 0:
        facts = {
            "product_id": product_id,
            "product_name": product_name,
            "status": "Needs Stock Count",
            "current_stock": current_stock,
            "daily_demand": round(daily_demand, 2) if daily_demand is not None else None,
        }
        return DecisionResult(
            product_id=product_id,
            status="Needs Stock Count",
            days_of_cover=None,
            reorder_point=None,
            raw_order_qty=None,
            recommended_order_qty=0,
            order_cost=0.0,
            order_by_date=None,
            margin_per_unit=margin_per_unit,
            margin_at_risk=0.0,
            cash_tied_up=0.0,
            days_since_last_sale=days_since_last_sale,
            stock_advice_disabled=True,
            facts=facts,
            explanation_text=(
                f"{product_name} shows negative stock ({current_stock:g} units). "
                "Verify physical stock count before ordering."
            ),
        )

    cash_tied_up = round(max(0.0, current_stock) * max(0.0, unit_cost), 2)

    # Guard 3: Under 14 days of history -> no forecast
    if not forecast_allowed or daily_demand is None or daily_error is None:
        facts = {
            "product_id": product_id,
            "product_name": product_name,
            "status": "Insufficient Data",
            "current_stock": current_stock,
            "confidence": confidence,
        }
        return DecisionResult(
            product_id=product_id,
            status="Insufficient Data",
            days_of_cover=None,
            reorder_point=None,
            raw_order_qty=None,
            recommended_order_qty=0,
            order_cost=0.0,
            order_by_date=None,
            margin_per_unit=margin_per_unit,
            margin_at_risk=0.0,
            cash_tied_up=cash_tied_up,
            days_since_last_sale=days_since_last_sale,
            stock_advice_disabled=True,
            facts=facts,
            explanation_text=insufficient_reason or "Not enough sales history (under 14 days) to forecast.",
        )

    d = max(0.0, float(daily_demand))
    s = max(0.0, float(daily_error))
    l_days = max(1, int(lead_time_days))

    days_of_cover: Optional[float]
    if d > 1e-6:
        days_of_cover = round(current_stock / d, 2)
    else:
        days_of_cover = 999.0 if current_stock > 0 else 0.0

    rop = round(compute_reorder_point(d, s, l_days), 2)

    # First-match-wins status priority: Dead -> Slow -> Critical -> Reorder -> Healthy
    if days_since_last_sale is not None and days_since_last_sale >= 90:
        status = "Dead"
    elif (
        (days_since_last_sale is not None and days_since_last_sale >= 30)
        or (days_of_cover is not None and days_of_cover > 90.0)
        or (d <= 1e-6 and current_stock > 0)
    ):
        status = "Slow"
    elif (days_of_cover is not None and days_of_cover < l_days) or (current_stock <= 0 and d > 0):
        status = "Critical"
    elif current_stock <= max(rop, reorder_level):
        status = "Reorder"
    else:
        status = "Healthy"

    # Parse explicit batch expiry date if available
    days_to_expiry: Optional[int] = None
    if expiry_date:
        try:
            days_to_expiry = (date.fromisoformat(expiry_date) - reference_date).days
        except ValueError:
            days_to_expiry = None

    expiry_order_paused = False
    expiry_capped = False

    # Never recommend ordering Dead or Slow items
    if status in ("Dead", "Slow"):
        raw_qty, rec_qty = 0.0, 0
        order_cost = 0.0
        order_by_date = None
        margin_at_risk = 0.0
    else:
        raw_qty, rec_qty = compute_order_quantity(
            daily_demand=d,
            daily_error=s,
            lead_time_days=l_days,
            current_stock=current_stock,
            on_order_qty=on_order_qty,
            pack_size=pack_size,
        )

        # Act automatically on expiring stock:
        # 1) Pause buying if batch expires within 14d and current stock can cover demand until expiry (or <= 5d left)
        if rec_qty > 0 and days_to_expiry is not None and days_to_expiry <= 14:
            if days_to_expiry <= 5 or current_stock >= d * max(1, days_to_expiry):
                raw_qty, rec_qty = 0.0, 0
                expiry_order_paused = True

        # 2) Otherwise cap order quantity by shelf life so new stock does not expire unsold
        if rec_qty > 0 and shelf_life_days is not None and shelf_life_days > 0 and d > 1e-6:
            safe_days = max(l_days, int(shelf_life_days) - 3)
            max_sellable = max(0.0, d * safe_days - current_stock - max(0, on_order_qty))
            ps = max(1, int(pack_size))
            max_safe_qty = int(math.floor(max_sellable / ps) * ps)
            if rec_qty > max_safe_qty:
                rec_qty = max(0, max_safe_qty)
                expiry_capped = True

        order_cost = round(rec_qty * unit_cost, 2)

        if status in ("Critical", "Reorder") and rec_qty > 0:
            days_until_rop = max(0, int(math.floor((current_stock - rop) / d))) if d > 1e-6 else 0
            order_by_date = (reference_date + timedelta(days=days_until_rop)).isoformat()
            # Shortfall over lead + review horizon drives margin at risk ranking
            horizon_demand = d * (l_days + REVIEW_PERIOD_DAYS)
            shortfall = max(0.0, horizon_demand - current_stock - on_order_qty)
            margin_at_risk = round(shortfall * margin_per_unit, 2)
        else:
            order_by_date = None
            margin_at_risk = 0.0

    facts = {
        "product_id": product_id,
        "product_name": product_name,
        "status": status,
        "daily_demand": round(d, 2),
        "daily_error": round(s, 2),
        "lead_time_days": l_days,
        "lead_time_assumed": lead_time_assumed,
        "review_period_days": REVIEW_PERIOD_DAYS,
        "service_z": SERVICE_Z,
        "current_stock": round(current_stock, 2),
        "on_order_qty": on_order_qty,
        "pack_size": pack_size,
        "days_of_cover": days_of_cover,
        "reorder_point": round(rop, 1),
        "file_reorder_level": reorder_level,
        "raw_order_qty": round(raw_qty, 1),
        "recommended_order_qty": rec_qty,
        "order_cost": order_cost,
        "margin_per_unit": margin_per_unit,
        "margin_at_risk": margin_at_risk,
        "cash_tied_up": cash_tied_up,
        "days_since_last_sale": days_since_last_sale,
        "confidence": confidence,
        "shelf_life_days": shelf_life_days,
        "expiry_date": expiry_date,
        "days_to_expiry": days_to_expiry,
        "expiry_order_paused": expiry_order_paused,
        "expiry_capped": expiry_capped,
    }

    explanation_text = build_template_explanation(facts, is_unknown_product=is_unknown_product)

    return DecisionResult(
        product_id=product_id,
        status=status,
        days_of_cover=days_of_cover,
        reorder_point=round(rop, 2),
        raw_order_qty=raw_qty,
        recommended_order_qty=rec_qty,
        order_cost=order_cost,
        order_by_date=order_by_date,
        margin_per_unit=margin_per_unit,
        margin_at_risk=margin_at_risk,
        cash_tied_up=cash_tied_up,
        days_since_last_sale=days_since_last_sale,
        stock_advice_disabled=False,
        facts=facts,
        explanation_text=explanation_text,
    )


def build_template_explanation(
    facts: Dict[str, Any],
    is_unknown_product: bool = False,
    lang: str = "en",
) -> str:
    """Build deterministic plain-language sentence grounded solely in computed facts."""
    name = facts.get("product_name", "Item")
    status = facts.get("status", "Healthy")
    d = facts.get("daily_demand", 0.0)
    cover = facts.get("days_of_cover", 0.0)
    l_days = facts.get("lead_time_days", 7)
    stock = float(facts.get("current_stock") or 0.0)
    rec_qty = facts.get("recommended_order_qty", 0)
    rop = facts.get("reorder_point", 0.0)
    cash = float(facts.get("cash_tied_up") or 0.0)
    days_idle = facts.get("days_since_last_sale")

    if is_unknown_product:
        if lang == "hi":
            return f"{name} बिक्री में मिला लेकिन सूची में नहीं है; कृपया विवरण जोड़ें।"
        if lang == "or":
            return f"{name} ବିକ୍ରିରେ ଅଛି କିନ୍ତୁ ତାଲିକାରେ ନାହିଁ; ଦୟାକରି ବିବରଣୀ ଯୋଡ଼ନ୍ତୁ।"
        return f"{name} appeared in sales without a matching catalog entry; please add product details."

    if lang == "hi":
        if status == "Dead":
            return f"{name} पिछले {days_idle} दिनों से नहीं बिका और Rs {cash:,.0f} फँसे हैं; नया ऑर्डर न करें।"
        if status == "Slow":
            cover_txt = "बिक्री न के बराबर" if d <= 1e-6 else f"{cover} दिन का स्टॉक"
            return f"{name} की बिक्री धीमी है ({cover_txt}, {days_idle} दिन से बिक्री नहीं) और Rs {cash:,.0f} फँसे हैं; अभी न खरीदें।"
        if status == "Critical":
            return f"{name} केवल {stock:g} बचा है ({d}/दिन बिक्री, {cover} दिन चलेगा), आने में {l_days} दिन लगते हैं; तुरंत {rec_qty} मँगवाएँ।"
        if status == "Reorder":
            return f"{name} का स्टॉक {stock:g} है (सीमा {rop}); {l_days} दिन की सप्लाई के लिए {rec_qty} ऑर्डर करें।"
        return f"{name} सुरक्षित है: {stock:g} स्टॉक ({cover} दिन चलेगा, रोज़ {d} बिक्री)।"

    if lang == "or":
        if status == "Dead":
            return f"{name} ଗତ {days_idle} ଦିନ ହେବ ବିକ୍ରି ହୋଇନାହିଁ ଏବଂ Rs {cash:,.0f} ଅଟକିଛି; ନୂଆ ଅର୍ଡର କରନ୍ତୁ ନାହିଁ।"
        if status == "Slow":
            cover_txt = "ବିକ୍ରି ପ୍ରାୟ ଶୂନ" if d <= 1e-6 else f"{cover} ଦିନର ଷ୍ଟକ୍"
            return f"{name} ଧୀରେ ବିକ୍ରି ହେଉଛି ({cover_txt}, {days_idle} ଦିନ ବିକ୍ରି ନାହିଁ), Rs {cash:,.0f} ଅଟକିଛି; ଏବେ କିଣନ୍ତୁ ନାହିଁ।"
        if status == "Critical":
            return f"{name} ମାତ୍ର {stock:g} ଅଛି ({d}/ଦିନ ବିକ୍ରି, {cover} ଦିନ ଚାଲିବ), ଆସିବାକୁ {l_days} ଦିନ ଲାଗେ; ତୁରନ୍ତ {rec_qty} ଅର୍ଡର କରନ୍ତୁ।"
        if status == "Reorder":
            return f"{name} ଷ୍ଟକ୍ {stock:g} ଅଛି (ସୀମା {rop}); {l_days} ଦିନ ଯୋଗାଣ ପାଇଁ {rec_qty} ଅର୍ଡର କରନ୍ତୁ।"
        return f"{name} ସୁରକ୍ଷିତ ଅଛି: {stock:g} ଷ୍ଟକ୍ ({cover} ଦିନ ଚାଲିବ, ଦୈନିକ {d} ବିକ୍ରି)।"

    lt_note = " (7-day lead time assumed)" if facts.get("lead_time_assumed") else ""

    if status == "Dead":
        return (
            f"{name} has had no sales for {days_idle} days and holds Rs {cash:,.0f} in cash; "
            "do not reorder and consider clearance."
        )
    if status == "Slow":
        cover_txt = "near-zero recent daily sales" if d <= 1e-6 else f"{cover} days of cover"
        return (
            f"{name} is slow-moving ({cover_txt}, {days_idle} days since last sale) "
            f"with Rs {cash:,.0f} tied up; hold off on reordering."
        )
    if status == "Critical":
        return (
            f"{name} has {stock:g} units (~{cover} days of cover at {d}/day) against a "
            f"{l_days}-day lead time{lt_note}; order {rec_qty} units immediately."
        )
    if status == "Reorder":
        return (
            f"{name} stock ({stock:g} units) is at or below reorder threshold ({rop}); "
            f"order {rec_qty} units (pack-rounded) for {l_days}-day lead time{lt_note}."
        )
    return (
        f"{name} is healthy with {stock:g} units (~{cover} days of cover at {d}/day) "
        f"above reorder point {rop}."
    )
