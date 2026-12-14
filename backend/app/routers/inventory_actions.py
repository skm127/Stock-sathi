"""Action list, product detail, and horizon forecast endpoints."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, HTTPException, Query

from app.core.ingestion import query_actions, query_horizon_forecasts, query_product_detail
from app.db.database import db_session
from app.schemas.api_schemas import ActionsResponse, ForecastHorizonResponse, ProductDetailResponse

router = APIRouter(tags=["Actions & Forecasts"])


@router.get("/actions", response_model=ActionsResponse)
def get_actions(
    status: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    lang: str = Query(default="en"),
    role: str = Query(default="owner"),
) -> ActionsResponse:
    """Return top KPIs and ranked product replenishment actions (redacts costs in employee role)."""
    with db_session() as conn:
        result = query_actions(conn, status_filter=status, search=search, lang=lang)
    if result is None:
        raise HTTPException(status_code=404, detail="No dataset loaded yet.")
    if role == "employee":
        result["kpis"]["margin_at_risk"] = 0.0
        result["kpis"]["cash_in_slow_dead"] = 0.0
        result["kpis"]["recommended_order_spend"] = 0.0
        for item in result["items"]:
            item["unit_cost"] = 0.0
            item["selling_price"] = 0.0
            item["margin_per_unit"] = 0.0
            item["margin_at_risk"] = 0.0
            item["cash_tied_up"] = 0.0
            item["order_cost"] = 0.0
    return ActionsResponse(**result)


@router.get("/products/{product_id}", response_model=ProductDetailResponse)
def get_product(
    product_id: str,
    days: int = Query(default=30, ge=1, le=90),
    lang: str = Query(default="en"),
) -> ProductDetailResponse:
    """Return history, forecast band, anomalies, and Why breakdown for a SKU."""
    with db_session() as conn:
        result = query_product_detail(conn, product_id=product_id, horizon_days=days, lang=lang)
    if result is None:
        raise HTTPException(status_code=404, detail=f"Product '{product_id}' not found.")
    return ProductDetailResponse(**result)


@router.get("/forecast", response_model=ForecastHorizonResponse)
def get_forecast(days: int = Query(default=30, ge=1, le=90)) -> ForecastHorizonResponse:
    """Return forecasts across all products for a selected horizon (1-90 days)."""
    with db_session() as conn:
        result = query_horizon_forecasts(conn, horizon_days=days)
    if result is None:
        raise HTTPException(status_code=404, detail="No dataset loaded yet.")
    return ForecastHorizonResponse(**result)
