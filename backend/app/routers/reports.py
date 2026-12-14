"""Time Machine replay and Test Report audit endpoints (Phase 4)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.core.replay import run_time_machine_replay
from app.core.test_report import build_test_report
from app.db.database import db_session
from app.schemas.api_schemas import ReplayRequest, ReplayResponse, TestReportResponse

router = APIRouter(tags=["Replay & Audit"])


@router.post("/replay", response_model=ReplayResponse)
def post_replay(payload: ReplayRequest) -> ReplayResponse:
    """Run zero-leakage Time Machine replay from cutoff_date across payload.days."""
    if payload.days < 7 or payload.days > 60:
        raise HTTPException(status_code=400, detail="Replay window must be between 7 and 60 days.")
    with db_session() as conn:
        try:
            result = run_time_machine_replay(
                conn,
                cutoff_date_str=payload.cutoff_date,
                replay_days=payload.days,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    if result is None:
        raise HTTPException(
            status_code=404,
            detail="Load both sales and inventory data before running Time Machine replay.",
        )
    return ReplayResponse(**result)


@router.get("/test-report", response_model=TestReportResponse)
def get_test_report() -> TestReportResponse:
    """Return full row accounting, rupee reconciliation, holdout WAPE, and answer-key audit."""
    with db_session() as conn:
        report = build_test_report(conn)
    if report is None:
        raise HTTPException(status_code=404, detail="No dataset loaded yet.")
    return TestReportResponse(**report)
