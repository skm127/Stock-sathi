"""Tests for the two-way WhatsApp Stock Order Bot (Meta Cloud webhook + Sandbox)."""

from __future__ import annotations

import hashlib
import hmac
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.core.whatsapp_client import normalize_phone, phones_match, verify_meta_webhook_signature
from app.db.database import init_db
from app.main import app


@pytest.fixture()
def bot_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "test_whatsapp_bot.db"
    monkeypatch.setattr(settings, "stocksaathi_db_path", str(db_file))
    monkeypatch.setattr(settings, "whatsapp_provider", "sandbox")
    monkeypatch.setattr(settings, "whatsapp_access_token", "")
    monkeypatch.setattr(settings, "whatsapp_verify_token", "unit_test_verify_token")
    monkeypatch.setattr(settings, "whatsapp_app_secret", "unit_test_secret")
    init_db(db_file)
    with TestClient(app) as tc:
        assert tc.post("/upload/sample").status_code == 200
        assert (
            tc.post(
                "/login",
                json={
                    "role": "owner",
                    "owner_name": "Ramesh Mohanty",
                    "shop_name": "Mohanty Kirana",
                    "state": "Odisha",
                    "warehouse_phone": "9876543210",
                    "owner_whatsapp_phone": "9811112222",
                    "whatsapp_opt_in": True,
                    "bot_language": "en",
                },
            ).status_code
            == 200
        )
        yield tc


def _sign_meta(body: bytes, secret: str) -> str:
    return "sha256=" + hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()


def test_whatsapp_phone_normalization_and_hmac_signature() -> None:
    assert normalize_phone("9876543210") == "919876543210"
    assert normalize_phone("+91-98765 43210") == "919876543210"
    assert normalize_phone("09876543210") == "919876543210"
    assert phones_match("9876543210", "+91 9876543210") is True
    assert phones_match("123", "123") is False

    body = b'{"entry": []}'
    sig = _sign_meta(body, "my_secret")
    assert verify_meta_webhook_signature(body, sig, app_secret="my_secret") is True
    assert verify_meta_webhook_signature(body, "sha256=deadbeef", app_secret="my_secret") is False
    assert verify_meta_webhook_signature(body, None, app_secret="my_secret") is False


def test_webhook_verification_and_hmac_rejection(bot_client: TestClient) -> None:
    ok = bot_client.get(
        "/whatsapp/webhook",
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": "unit_test_verify_token",
            "hub.challenge": "998877",
        },
    )
    assert ok.status_code == 200
    assert ok.text == "998877"

    bad_tok = bot_client.get(
        "/whatsapp/webhook",
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": "wrong",
            "hub.challenge": "998877",
        },
    )
    assert bad_tok.status_code == 403

    forged = bot_client.post(
        "/whatsapp/webhook",
        content=b'{"entry":[]}',
        headers={"X-Hub-Signature-256": "sha256=bad"},
    )
    assert forged.status_code == 403


def test_two_way_owner_approval_supplier_confirm_and_delivery(bot_client: TestClient) -> None:
    # 1. Notify Owner only -> Rule 6: NEVER messages supplier before owner approval
    notif_res = bot_client.post("/whatsapp/notify-owner")
    assert notif_res.status_code == 200
    st1 = notif_res.json()
    assert st1["auto_sent"] is False
    assert st1["owner_whatsapp_phone"] == "9811112222"
    assert len(st1["dispatches"]) == 1
    disp = st1["dispatches"][0]
    disp_id = disp["id"]
    assert disp["bot_status"] == "pending_owner_approval"
    assert all(m["peer_role"] == "owner" for m in st1["messages"])

    first_item = disp["items"][0]
    pid = first_item["product_id"]
    ordered_units = int(first_item["units_needed"])
    p_before = next(i for i in bot_client.get("/actions").json()["items"] if i["product_id"] == pid)
    stock_before = float(p_before["current_stock"])
    on_order_before = int(p_before["on_order_qty"])

    # 2. Unknown phone cannot trigger approval
    unknown = bot_client.post(
        "/whatsapp/sandbox/inbound",
        json={"sender_phone": "9900000000", "text_body": f"APPROVE {disp_id}"},
    ).json()
    assert unknown["handled"] is False
    assert unknown["peer_role"] == "unknown"
    assert bot_client.get("/whatsapp/status").json()["dispatches"][0]["bot_status"] == "pending_owner_approval"

    # 3. Signed Meta Webhook from Owner approves and sends to Supplier
    owner_payload = json.dumps(
        {
            "entry": [
                {
                    "changes": [
                        {
                            "value": {
                                "messages": [
                                    {
                                        "from": "919811112222",
                                        "id": "wamid.in.owner1",
                                        "type": "interactive",
                                        "interactive": {
                                            "type": "button_reply",
                                            "button_reply": {"id": f"APPROVE:{disp_id}", "title": "Approve Send"},
                                        },
                                    }
                                ]
                            }
                        }
                    ]
                }
            ]
        }
    ).encode("utf-8")
    wh_owner = bot_client.post(
        "/whatsapp/webhook",
        content=owner_payload,
        headers={"X-Hub-Signature-256": _sign_meta(owner_payload, "unit_test_secret")},
    )
    assert wh_owner.status_code == 200
    assert wh_owner.json()["messages_processed"] == 1

    st2 = bot_client.get("/whatsapp/status").json()
    disp2 = next(d for d in st2["dispatches"] if d["id"] == disp_id)
    assert disp2["bot_status"] == "sent_to_supplier"
    assert disp2["approval_channel"] == "whatsapp_owner"
    supplier_wamid = disp2["wa_message_id"]
    assert supplier_wamid and supplier_wamid.startswith("wamid.sandbox.")

    # 4. Delivery receipt webhook updates delivery_status -> 'read'
    receipt_payload = json.dumps(
        {"entry": [{"changes": [{"value": {"statuses": [{"id": supplier_wamid, "status": "read"}]}}]}]}
    ).encode("utf-8")
    wh_rcpt = bot_client.post(
        "/whatsapp/webhook",
        content=receipt_payload,
        headers={"X-Hub-Signature-256": _sign_meta(receipt_payload, "unit_test_secret")},
    )
    assert wh_rcpt.status_code == 200
    assert wh_rcpt.json()["statuses_updated"] == 1

    # 5. Supplier replies CONFIRM + ETA via signed webhook -> updates ETA & on_order_qty
    sup_payload = json.dumps(
        {
            "entry": [
                {
                    "changes": [
                        {
                            "value": {
                                "messages": [
                                    {
                                        "from": "919876543210",
                                        "id": "wamid.in.sup1",
                                        "type": "text",
                                        "text": {"body": f"Confirmed Dispatch #{disp_id}, ETA 2026-12-20"},
                                    }
                                ]
                            }
                        }
                    ]
                }
            ]
        }
    ).encode("utf-8")
    wh_sup = bot_client.post(
        "/whatsapp/webhook",
        content=sup_payload,
        headers={"X-Hub-Signature-256": _sign_meta(sup_payload, "unit_test_secret")},
    )
    assert wh_sup.status_code == 200

    st3 = bot_client.get("/whatsapp/status").json()
    disp3 = next(d for d in st3["dispatches"] if d["id"] == disp_id)
    assert disp3["bot_status"] == "supplier_confirmed"
    assert disp3["supplier_eta_date"] == "2026-12-20"
    p_mid = next(i for i in bot_client.get("/actions").json()["items"] if i["product_id"] == pid)
    assert p_mid["on_order_qty"] == on_order_before + ordered_units

    # 6. Mark Delivered moves units from on_order_qty -> current_stock
    deliv_res = bot_client.post(f"/whatsapp/dispatch/{disp_id}/delivered")
    assert deliv_res.status_code == 200
    disp4 = next(d for d in deliv_res.json()["dispatches"] if d["id"] == disp_id)
    assert disp4["bot_status"] == "delivered"
    p_after = next(i for i in bot_client.get("/actions").json()["items"] if i["product_id"] == pid)
    assert p_after["current_stock"] == stock_before + ordered_units
    assert p_after["on_order_qty"] == on_order_before


def test_owner_conversational_commands_and_budget_dispatch(bot_client: TestClient) -> None:
    # BUY 15000 matches deterministic Money Planner
    plan = bot_client.post("/plan", json={"budget": 15000, "subtract_dues": True}).json()
    buy_res = bot_client.post(
        "/whatsapp/sandbox/inbound",
        json={"sender_phone": "9811112222", "text_body": "BUY 15000"},
    ).json()
    assert buy_res["handled"] is True
    assert f"Rs. {plan['spent']:,.0f}" in buy_res["reply_text"]

    # CRITICAL, CHECK P001, DUES commands work cleanly
    for cmd in ("CRITICAL", "CHECK P001", "DUES"):
        r = bot_client.post(
            "/whatsapp/sandbox/inbound",
            json={"sender_phone": "9811112222", "text_body": cmd},
        )
        assert r.status_code == 200 and r.json()["handled"] is True

    # Budget-fitted explicit dispatch strictly respects budget ceiling
    b_disp = bot_client.post("/whatsapp/dispatch/send", json={"budget_cap": 15000}).json()
    assert b_disp["dispatches"][0]["total_cost"] <= 15000.0
    assert b_disp["dispatches"][0]["bot_status"] == "sent_to_supplier"
