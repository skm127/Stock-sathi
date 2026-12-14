"""Phase 5 API routes: Money Leak Meter, Sales Growth, Events, Stock CRUD, Dues, Login, Agent."""

from __future__ import annotations

from typing import List

from fastapi import APIRouter, HTTPException, Query

from app.core.extras import (
    approve_warehouse_dispatch,
    archive_stock_item,
    build_auto_warehouse_dispatch,
    compute_festive_timeline,
    compute_money_leak_meter,
    compute_sales_summary,
    create_due,
    create_event,
    create_shortage_notification,
    delete_event,
    get_shop_profile,
    get_sync_status,
    list_dues,
    list_events,
    list_notifications,
    login_or_update_profile,
    run_autonomous_agent_check,
    toggle_due_settled,
    update_stock_item,
    upsert_stock_item,
)
from app.core.market_prices import compute_price_watch
from app.db.database import db_session
from app.schemas.api_schemas import (
    AgentRunResponse,
    DueCreateRequest,
    DuePatchRequest,
    DueSchema,
    EventCreateRequest,
    EventSchema,
    FestiveTimelineResponse,
    LoginRequest,
    LoginResponse,
    MoneyLeakResponse,
    NotificationSchema,
    PriceWatchResponse,
    SalesSummaryResponse,
    ShopProfileResponse,
    ShortageReportRequest,
    StockPatchRequest,
    StockUpsertRequest,
    SyncStatusResponse,
    WarehouseDispatchResponse,
)

router = APIRouter(tags=["Phase 5 Extras"])


@router.get("/money-leak", response_model=MoneyLeakResponse)
def get_money_leak() -> MoneyLeakResponse:
    with db_session() as conn:
        res = compute_money_leak_meter(conn)
    if res is None:
        raise HTTPException(status_code=404, detail="No dataset loaded yet.")
    return MoneyLeakResponse(**res)


@router.get("/festive-timeline", response_model=FestiveTimelineResponse)
def get_festive_timeline() -> FestiveTimelineResponse:
    """Return upcoming festival & seasonal timelines with historical uplifts and extra stocks needed."""
    with db_session() as conn:
        res = compute_festive_timeline(conn)
    if res is None:
        raise HTTPException(status_code=404, detail="No dataset loaded yet.")
    return FestiveTimelineResponse(**res)


@router.get("/price-watch", response_model=PriceWatchResponse)
def get_price_watch() -> PriceWatchResponse:
    """Return Price Watch cost deltas, Margin Guard (<= MRP), Buy More/Less hints & Expiry alerts."""
    with db_session() as conn:
        res = compute_price_watch(conn)
    if res is None:
        raise HTTPException(status_code=404, detail="No dataset loaded yet.")
    return PriceWatchResponse(**res)


@router.get("/sync-status", response_model=SyncStatusResponse)
def get_live_sync_status() -> SyncStatusResponse:
    """Lightweight pulse endpoint so frontend screens auto-refresh when data/alerts change."""
    with db_session() as conn:
        return SyncStatusResponse(**get_sync_status(conn))


@router.get("/sales-summary", response_model=SalesSummaryResponse)
def get_sales_summary(lang: str = Query(default="en")) -> SalesSummaryResponse:
    with db_session() as conn:
        res = compute_sales_summary(conn, lang=lang)
    if res is None:
        raise HTTPException(status_code=404, detail="No sales data loaded yet.")
    return SalesSummaryResponse(**res)


@router.get("/events", response_model=List[EventSchema])
def get_events() -> List[EventSchema]:
    with db_session() as conn:
        return [EventSchema(**e) for e in list_events(conn)]


@router.post("/events", response_model=EventSchema)
def post_event(payload: EventCreateRequest) -> EventSchema:
    with db_session() as conn:
        created = create_event(
            conn,
            name=payload.name,
            start_date=payload.start_date,
            end_date=payload.end_date,
            uplift_pct=payload.uplift_pct,
        )
    if created is None:
        raise HTTPException(status_code=404, detail="Upload sales data before adding events.")
    return EventSchema(**created)


@router.delete("/events/{event_id}")
def remove_event(event_id: int) -> dict[str, bool]:
    with db_session() as conn:
        ok = delete_event(conn, event_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Event not found.")
    return {"deleted": True}


@router.post("/stock")
def add_stock(payload: StockUpsertRequest) -> dict[str, str]:
    with db_session() as conn:
        return upsert_stock_item(conn, payload.model_dump())


@router.patch("/stock/{product_id}")
def patch_stock(product_id: str, payload: StockPatchRequest) -> dict[str, object]:
    with db_session() as conn:
        updated = update_stock_item(conn, product_id, payload.model_dump(exclude_none=True))
    if updated is None:
        raise HTTPException(status_code=404, detail=f"Product '{product_id}' not found.")
    return updated


@router.delete("/stock/{product_id}")
def delete_stock(product_id: str) -> dict[str, bool]:
    with db_session() as conn:
        archived = archive_stock_item(conn, product_id)
    if not archived:
        raise HTTPException(status_code=404, detail=f"Product '{product_id}' not found.")
    return {"archived": True}


@router.post("/stock/{product_id}/shortage")
def report_floor_shortage(product_id: str, payload: ShortageReportRequest) -> dict[str, object]:
    with db_session() as conn:
        notif = create_shortage_notification(conn, product_id, payload.note)
    if notif is None:
        raise HTTPException(status_code=404, detail=f"Product '{product_id}' not found.")
    return {"reported": True, "notification_id": notif["id"]}


@router.get("/dues", response_model=List[DueSchema])
def get_dues() -> List[DueSchema]:
    with db_session() as conn:
        rows = list_dues(conn)
    return [DueSchema(**{**r, "is_settled": bool(r["is_settled"])}) for r in rows]


@router.post("/dues", response_model=DueSchema)
def post_due(payload: DueCreateRequest) -> DueSchema:
    if payload.amount < 0:
        raise HTTPException(status_code=400, detail="Amount cannot be negative.")
    with db_session() as conn:
        created = create_due(conn, payload.model_dump())
    return DueSchema(**{**created, "is_settled": bool(created["is_settled"])})


@router.patch("/dues/{due_id}", response_model=DueSchema)
def patch_due(due_id: int, payload: DuePatchRequest) -> DueSchema:
    with db_session() as conn:
        updated = toggle_due_settled(conn, due_id, payload.is_settled)
    if updated is None:
        raise HTTPException(status_code=404, detail="Due record not found.")
    return DueSchema(**{**updated, "is_settled": bool(updated["is_settled"])})


@router.get("/profile", response_model=ShopProfileResponse)
def get_profile() -> ShopProfileResponse:
    """Return active shop owner profile (name, shop name, state, warehouse contact)."""
    with db_session() as conn:
        return ShopProfileResponse(**get_shop_profile(conn))


@router.get("/warehouse-dispatch", response_model=WarehouseDispatchResponse)
def get_warehouse_dispatch() -> WarehouseDispatchResponse:
    """Return auto-prepared warehouse WhatsApp supply plan with SKUs, boxes, and delivery dates."""
    with db_session() as conn:
        res = build_auto_warehouse_dispatch(conn)
    if res is None:
        raise HTTPException(status_code=404, detail="No dataset loaded yet.")
    return WarehouseDispatchResponse(**res)


@router.post("/warehouse-dispatch/approve", response_model=WarehouseDispatchResponse)
def post_approve_warehouse_dispatch() -> WarehouseDispatchResponse:
    """Log owner's one-tap approval to dispatch the prepared warehouse WhatsApp query."""
    with db_session() as conn:
        res = approve_warehouse_dispatch(conn)
    if res is None:
        raise HTTPException(status_code=404, detail="No dataset loaded yet.")
    return WarehouseDispatchResponse(**res)


@router.post("/login", response_model=LoginResponse)
def post_login(payload: LoginRequest) -> LoginResponse:
    with db_session() as conn:
        try:
            res = login_or_update_profile(conn, payload.model_dump())
        except ValueError as exc:
            raise HTTPException(status_code=401, detail=str(exc)) from exc
    return LoginResponse(**res)


@router.get("/notifications", response_model=List[NotificationSchema])
def get_notifications() -> List[NotificationSchema]:
    with db_session() as conn:
        return [NotificationSchema(**n) for n in list_notifications(conn)]


@router.post("/agent/run", response_model=AgentRunResponse)
def trigger_agent_run() -> AgentRunResponse:
    """Run StockSaathi mini autonomous check on demand; drafts recommendations without ordering."""
    with db_session() as conn:
        res = run_autonomous_agent_check(conn)
    return AgentRunResponse(**res)
