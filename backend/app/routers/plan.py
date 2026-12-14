"""Money Planner and Shock Test endpoint."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.core.planner import compute_purchase_plan
from app.db.database import db_session
from app.schemas.api_schemas import PlanRequest, PlanResponse

router = APIRouter(tags=["Money Planner"])


@router.post("/plan", response_model=PlanResponse)
def post_plan(payload: PlanRequest) -> PlanResponse:
    """Rank packs by margin protected per rupee spent and fit within budget."""
    if payload.budget < 0:
        raise HTTPException(status_code=400, detail="Budget must be non-negative.")

    with db_session() as conn:
        result = compute_purchase_plan(
            conn,
            budget=payload.budget,
            subtract_dues=payload.subtract_dues,
            demand_uplift_pct=payload.demand_uplift_pct,
            extra_lead_days=payload.extra_lead_days,
        )
    if result is None:
        raise HTTPException(status_code=404, detail="No dataset loaded yet.")
    return PlanResponse(**result)
