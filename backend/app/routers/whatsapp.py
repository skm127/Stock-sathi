"""FastAPI routes for the two-way WhatsApp Stock Order Bot and Meta Cloud webhook."""

from __future__ import annotations

import json
from typing import Any, Dict, Optional

from fastapi import APIRouter, Header, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse

from app.config import settings
from app.core.whatsapp_bot import (
    approve_and_send_dispatch,
    get_whatsapp_status,
    handle_inbound_whatsapp,
    mark_dispatch_delivered,
    notify_owner_for_approval,
    process_meta_webhook_payload,
)
from app.core.whatsapp_client import verify_meta_webhook_signature
from app.db.database import db_session
from app.schemas.api_schemas import (
    WhatsAppBotStatusResponse,
    WhatsAppSandboxInboundRequest,
    WhatsAppSendRequest,
)

router = APIRouter(prefix="/whatsapp", tags=["WhatsApp Bot"])


@router.get("/status", response_model=WhatsAppBotStatusResponse)
def whatsapp_status() -> WhatsAppBotStatusResponse:
    """Return active WhatsApp bot provider mode, dispatch pipeline, and message log."""
    with db_session() as conn:
        return WhatsAppBotStatusResponse(**get_whatsapp_status(conn))


@router.post("/notify-owner", response_model=WhatsAppBotStatusResponse)
def whatsapp_notify_owner() -> WhatsAppBotStatusResponse:
    """Draft pending warehouse order and send approval buttons ONLY to owner_whatsapp_phone."""
    with db_session() as conn:
        try:
            res = notify_owner_for_approval(conn)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    return WhatsAppBotStatusResponse(**res)


@router.post("/dispatch/send", response_model=WhatsAppBotStatusResponse)
def whatsapp_send_dispatch(payload: WhatsAppSendRequest) -> WhatsAppBotStatusResponse:
    """Explicit owner action: approve and send order list to warehouse/supplier WhatsApp."""
    with db_session() as conn:
        try:
            res = approve_and_send_dispatch(
                conn,
                dispatch_id=payload.dispatch_id,
                approval_channel="web_ui",
                budget_cap=payload.budget_cap,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    return WhatsAppBotStatusResponse(**res)


@router.post("/dispatch/{dispatch_id}/delivered", response_model=WhatsAppBotStatusResponse)
def whatsapp_mark_delivered(dispatch_id: int) -> WhatsAppBotStatusResponse:
    """Receive delivered dispatch quantities into live inventory stock."""
    with db_session() as conn:
        try:
            res = mark_dispatch_delivered(conn, dispatch_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
    return WhatsAppBotStatusResponse(**res)


@router.post("/sandbox/inbound")
def whatsapp_sandbox_inbound(payload: WhatsAppSandboxInboundRequest) -> Dict[str, Any]:
    """Simulate an incoming WhatsApp text or quick-reply button press from owner or supplier."""
    with db_session() as conn:
        return handle_inbound_whatsapp(
            conn,
            sender_phone=payload.sender_phone,
            text_body=payload.text_body,
            button_id=payload.button_id,
            peer_hint=payload.peer_hint,
        )


@router.get("/webhook")
def whatsapp_webhook_verify(
    hub_mode: Optional[str] = Query(default=None, alias="hub.mode"),
    hub_verify_token: Optional[str] = Query(default=None, alias="hub.verify_token"),
    hub_challenge: Optional[str] = Query(default=None, alias="hub.challenge"),
) -> PlainTextResponse:
    """Meta WhatsApp Cloud API webhook verification handshake."""
    if hub_mode == "subscribe" and hub_verify_token == settings.whatsapp_verify_token and hub_challenge is not None:
        return PlainTextResponse(content=hub_challenge, status_code=200)
    raise HTTPException(status_code=403, detail="Webhook verify token mismatch.")


@router.post("/webhook")
async def whatsapp_webhook_receive(
    request: Request,
    x_hub_signature_256: Optional[str] = Header(default=None),
) -> Dict[str, Any]:
    """Receive Meta Cloud API inbound messages and delivery/read status updates."""
    raw_body = await request.body()
    if not verify_meta_webhook_signature(raw_body, x_hub_signature_256):
        raise HTTPException(status_code=403, detail="Invalid X-Hub-Signature-256 signature.")

    try:
        payload = json.loads(raw_body.decode("utf-8") or "{}")
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=400, detail="Malformed webhook JSON.") from exc

    with db_session() as conn:
        return process_meta_webhook_payload(conn, payload)
