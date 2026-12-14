"""Two-way WhatsApp bot state machine for owner approvals, supplier tracking, and deterministic shop queries.

Non-Negotiable Rules preserved strictly:
  - Rule 1: Every numeric figure comes from tested calculation modules (planner, decisions, ingestion, extras).
  - Rule 6: Never sends an order or supplier WhatsApp message without explicit owner confirmation
    (in-app Approve tap or verified WhatsApp reply from owner_whatsapp_phone).
"""

from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from app.config import settings
from app.core.decisions import build_template_explanation
from app.core.extras import (
    _recompute_single_product_decision,
    build_auto_warehouse_dispatch,
    get_shop_profile,
    list_dues,
)
from app.core.ingestion import query_actions
from app.core.planner import compute_purchase_plan
from app.core.whatsapp_client import normalize_phone, phones_match, send_whatsapp_message
from app.db.database import get_active_dataset_id


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _touch_sync(conn: sqlite3.Connection, dataset_id: Optional[int]) -> None:
    if dataset_id is not None:
        conn.execute("UPDATE datasets SET auto_sync_at = ? WHERE id = ?", (_now_iso(), dataset_id))


def _insert_notification(
    conn: sqlite3.Connection,
    *,
    dataset_id: int,
    severity: str,
    title: str,
    body: str,
    payload: Dict[str, Any],
) -> None:
    conn.execute(
        """
        INSERT INTO notifications (dataset_id, severity, title, body, payload_json, created_at, is_read)
        VALUES (?, ?, ?, ?, ?, ?, 0)
        """,
        (dataset_id, severity, title, body, json.dumps(payload), _now_iso()),
    )


def _log_wa_message(
    conn: sqlite3.Connection,
    *,
    dataset_id: Optional[int],
    dispatch_id: Optional[int],
    direction: str,
    peer_role: str,
    phone: str,
    wa_message_id: Optional[str],
    message_type: str,
    body_text: str,
    payload: Dict[str, Any],
    delivery_status: str,
) -> int:
    cur = conn.execute(
        """
        INSERT INTO whatsapp_messages (
            dataset_id, dispatch_id, direction, peer_role, phone,
            wa_message_id, message_type, body_text, payload_json, delivery_status, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            dataset_id,
            dispatch_id,
            direction,
            peer_role,
            normalize_phone(phone) or (phone or ""),
            wa_message_id,
            message_type,
            body_text,
            json.dumps(payload),
            delivery_status,
            _now_iso(),
        ),
    )
    _touch_sync(conn, dataset_id)
    return int(cur.lastrowid)


def _apply_on_order_delta(
    conn: sqlite3.Connection,
    *,
    dataset_id: int,
    items: List[Dict[str, Any]],
    mode: str,  # 'add_on_order' | 'receive_delivered'
) -> int:
    """Update inventory on_order_qty / current_stock from structured dispatch items."""
    touched = 0
    now_iso = _now_iso()
    for it in items:
        pid = it.get("product_id")
        units = int(it.get("units_needed") or 0)
        if not pid or units <= 0:
            continue
        inv = conn.execute(
            "SELECT current_stock, on_order_qty FROM inventory WHERE dataset_id = ? AND product_id = ?",
            (dataset_id, pid),
        ).fetchone()
        if not inv:
            continue
        cur_on_order = int(inv["on_order_qty"] or 0)
        if mode == "add_on_order":
            new_on_order = cur_on_order + units
            conn.execute(
                "UPDATE inventory SET on_order_qty = ?, updated_at = ? WHERE dataset_id = ? AND product_id = ?",
                (new_on_order, now_iso, dataset_id, pid),
            )
        elif mode == "receive_delivered":
            cur_stock = float(inv["current_stock"] or 0.0)
            new_stock = cur_stock + units
            new_on_order = max(0, cur_on_order - units)
            conn.execute(
                "UPDATE inventory SET current_stock = ?, on_order_qty = ?, updated_at = ? WHERE dataset_id = ? AND product_id = ?",
                (new_stock, new_on_order, now_iso, dataset_id, pid),
            )
        _recompute_single_product_decision(conn, dataset_id, pid)
        touched += 1
    return touched


def _format_owner_approval_text(plan: Dict[str, Any], dispatch_id: int, lang: str) -> str:
    top_lines = "\n".join(
        f"• {it['product_name']}: {it['boxes_needed']} box ({it['units_needed']} pcs) by {it['requested_delivery_date']}"
        for it in plan["items"][:4]
    )
    extra = f"\n(+{len(plan['items']) - 4} more SKUs)" if len(plan["items"]) > 4 else ""
    if lang == "hi":
        return (
            f"StockSaathi अनुमोदन अनुरोध (#D{dispatch_id})\n"
            f"दुकान: {plan['shop_name']} ({plan['state']})\n"
            f"कुल: {plan['total_boxes']} बॉक्स | ₹{plan['total_cost']:,.0f} | डिलीवरी: {plan['earliest_delivery_date']}\n"
            f"{top_lines}{extra}\n\n"
            f"सप्लायर को भेजने के लिए APPROVE #{dispatch_id} दबाएं या HOLD लिखें।"
        )
    if lang == "or":
        return (
            f"StockSaathi ଅନୁମୋଦନ ଅନୁରୋଧ (#D{dispatch_id})\n"
            f"ଦୋକାନ: {plan['shop_name']} ({plan['state']})\n"
            f"ମୋଟ: {plan['total_boxes']} ବାକ୍ସ | ₹{plan['total_cost']:,.0f} | ଡେଲିଭରି: {plan['earliest_delivery_date']}\n"
            f"{top_lines}{extra}\n\n"
            f"ସପ୍ଲାୟରଙ୍କୁ ପଠାଇବାକୁ APPROVE #{dispatch_id} ବାଛନ୍ତୁ କିମ୍ବା HOLD ଲେଖନ୍ତୁ।"
        )
    return (
        f"StockSaathi Approval Request (#D{dispatch_id})\n"
        f"{plan['shop_name']} ({plan['state']})\n"
        f"Total: {plan['total_boxes']} boxes across {plan['total_items']} SKUs | Est. Rs. {plan['total_cost']:,.0f}\n"
        f"Earliest delivery needed: {plan['earliest_delivery_date']}\n"
        f"{top_lines}{extra}\n\n"
        f"Reply APPROVE {dispatch_id} or tap Approve Send to message your warehouse."
    )


def notify_owner_for_approval(conn: sqlite3.Connection) -> Dict[str, Any]:
    """Create a pending dispatch draft and message ONLY the registered owner for approval (Rule 6)."""
    plan = build_auto_warehouse_dispatch(conn)
    if plan is None:
        raise ValueError("No active dataset loaded yet.")
    if plan["total_items"] == 0:
        raise ValueError("No urgent reorder items found to draft for approval.")

    prof = get_shop_profile(conn)
    owner_phone = normalize_phone(prof.get("owner_whatsapp_phone"))
    if not owner_phone:
        raise ValueError("Set the Owner WhatsApp Number in Store Settings first before notifying owner.")

    now_iso = _now_iso()
    existing = conn.execute(
        """
        SELECT id FROM warehouse_dispatches
        WHERE dataset_id = ? AND bot_status = 'pending_owner_approval'
        ORDER BY id DESC LIMIT 1
        """,
        (plan["dataset_id"],),
    ).fetchone()

    if existing:
        dispatch_id = int(existing["id"])
        conn.execute(
            """
            UPDATE warehouse_dispatches
            SET warehouse_phone = ?, message_text = ?, total_boxes = ?, total_cost = ?, items_json = ?, created_at = ?
            WHERE id = ?
            """,
            (
                plan["warehouse_phone"],
                plan["message_text"],
                plan["total_boxes"],
                plan["total_cost"],
                json.dumps(plan["items"]),
                now_iso,
                dispatch_id,
            ),
        )
    else:
        cur = conn.execute(
            """
            INSERT INTO warehouse_dispatches (
                dataset_id, shop_name, owner_name, state, warehouse_phone,
                message_text, total_boxes, total_cost, status, items_json,
                approval_channel, bot_status, created_at, approved_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending_owner_approval', ?, 'whatsapp_owner', 'pending_owner_approval', ?, '')
            """,
            (
                plan["dataset_id"],
                plan["shop_name"],
                plan["owner_name"],
                plan["state"],
                plan["warehouse_phone"],
                plan["message_text"],
                plan["total_boxes"],
                plan["total_cost"],
                json.dumps(plan["items"]),
                now_iso,
            ),
        )
        dispatch_id = int(cur.lastrowid)

    lang = prof.get("bot_language") or "en"
    owner_msg = _format_owner_approval_text(plan, dispatch_id, lang)
    buttons = [
        (f"APPROVE:{dispatch_id}", "Approve Send"),
        (f"BUDGET:{dispatch_id}", "Fit Rs 25k Budget"),
        (f"HOLD:{dispatch_id}", "Hold Order"),
    ]
    res = send_whatsapp_message(to_phone=owner_phone, body_text=owner_msg, buttons=buttons)
    _log_wa_message(
        conn,
        dataset_id=plan["dataset_id"],
        dispatch_id=dispatch_id,
        direction="outbound",
        peer_role="owner",
        phone=owner_phone,
        wa_message_id=res.get("wa_message_id"),
        message_type="interactive",
        body_text=owner_msg,
        payload=res.get("payload") or {},
        delivery_status=res.get("delivery_status") or "sent",
    )
    conn.commit()
    return get_whatsapp_status(conn)


def _build_budget_dispatch_payload(
    conn: sqlite3.Connection,
    *,
    budget: float,
) -> Dict[str, Any]:
    plan = compute_purchase_plan(conn, budget=budget, subtract_dues=True)
    actions = query_actions(conn)
    if plan is None or actions is None:
        raise ValueError("Upload sales & inventory before planning a dispatch.")
    prof = get_shop_profile(conn)
    ref_str = actions.get("last_sales_date") or _now_iso()[:10]
    by_pid_act = {it["product_id"]: it for it in actions.get("items", [])}

    items_list: List[Dict[str, Any]] = []
    for bw in plan["buy_now"]:
        pid = bw["product_id"]
        act_it = by_pid_act.get(pid, {})
        pack = max(1, int(bw.get("pack_size") or 1))
        units = int(bw["recommended_order_qty"])
        boxes = int(bw["packs_ordered"])
        deliv = act_it.get("order_by_date") or ref_str
        items_list.append(
            {
                "product_id": pid,
                "product_name": bw["product_name"],
                "category": act_it.get("category") or "",
                "pack_size": pack,
                "boxes_needed": boxes,
                "units_needed": units,
                "requested_delivery_date": deliv,
                "estimated_cost": round(float(bw["total_cost"]), 2),
                "reason_tag": f"Budget Plan ({bw['status']})",
                "priority": 0 if bw["status"] == "Critical" else 1,
            }
        )

    total_boxes = sum(x["boxes_needed"] for x in items_list)
    total_cost = round(sum(x["estimated_cost"] for x in items_list), 2)
    earliest = min((x["requested_delivery_date"] for x in items_list), default=ref_str)
    lines = [
        f"{idx}. {x['product_name']} — {x['boxes_needed']} Boxes ({x['units_needed']} pcs) | Deliver on or before: {x['requested_delivery_date']}"
        for idx, x in enumerate(items_list[:20], start=1)
    ]
    header = (
        f"BUDGET-FITTED WAREHOUSE ORDER — {prof['shop_name']} ({prof['state']})\n"
        f"Requested by: {prof['owner_name']} | Budget Cap: Rs. {budget:,.0f}\n"
    )
    footer = (
        f"\nTotal: {total_boxes} Boxes across {len(items_list)} SKUs | Purchase Value: Rs. {total_cost:,.0f}\n"
        "Please confirm dispatch schedule and ETA."
    )
    return {
        "dataset_id": int(actions["dataset_id"]),
        "shop_name": prof["shop_name"],
        "owner_name": prof["owner_name"],
        "state": prof["state"],
        "warehouse_phone": prof["warehouse_phone"],
        "earliest_delivery_date": earliest,
        "total_items": len(items_list),
        "total_boxes": total_boxes,
        "total_cost": total_cost,
        "message_text": header + "\n" + ("\n".join(lines) if lines else "No packs fit inside budget.") + footer,
        "items": items_list,
    }


def approve_and_send_dispatch(
    conn: sqlite3.Connection,
    *,
    dispatch_id: Optional[int] = None,
    approval_channel: str = "web_ui",
    budget_cap: Optional[float] = None,
) -> Dict[str, Any]:
    """Explicit owner action -> persist approval and dispatch structured order to supplier WhatsApp."""
    prof = get_shop_profile(conn)
    supplier_phone = normalize_phone(prof.get("warehouse_phone"))
    if not supplier_phone:
        raise ValueError("Set the Warehouse / Supplier WhatsApp Number in Store Settings before sending.")

    now_iso = _now_iso()
    if dispatch_id is not None:
        row = conn.execute("SELECT * FROM warehouse_dispatches WHERE id = ?", (dispatch_id,)).fetchone()
        if not row:
            raise ValueError(f"Dispatch #{dispatch_id} not found.")
        row_d = dict(row)
        dataset_id = int(row_d["dataset_id"])
        message_text = row_d["message_text"]
        total_boxes = int(row_d["total_boxes"])
        total_cost = float(row_d["total_cost"])
        items_list = json.loads(row_d.get("items_json") or "[]")
        conn.execute(
            """
            UPDATE warehouse_dispatches
            SET status = 'approved_whatsapp', approval_channel = ?, approved_at = ?
            WHERE id = ?
            """,
            (approval_channel, now_iso, dispatch_id),
        )
    else:
        payload_plan = (
            _build_budget_dispatch_payload(conn, budget=budget_cap)
            if budget_cap is not None
            else build_auto_warehouse_dispatch(conn)
        )
        if payload_plan is None:
            raise ValueError("No active dataset loaded yet.")
        if payload_plan["total_items"] == 0:
            raise ValueError("No items eligible to send right now.")

        dataset_id = int(payload_plan["dataset_id"])
        message_text = payload_plan["message_text"]
        total_boxes = int(payload_plan["total_boxes"])
        total_cost = float(payload_plan["total_cost"])
        items_list = payload_plan["items"]
        cur = conn.execute(
            """
            INSERT INTO warehouse_dispatches (
                dataset_id, shop_name, owner_name, state, warehouse_phone,
                message_text, total_boxes, total_cost, status, items_json,
                approval_channel, bot_status, created_at, approved_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'approved_whatsapp', ?, ?, 'approved_pending_send', ?, ?)
            """,
            (
                dataset_id,
                payload_plan["shop_name"],
                payload_plan["owner_name"],
                payload_plan["state"],
                supplier_phone,
                message_text,
                total_boxes,
                total_cost,
                json.dumps(items_list),
                approval_channel,
                now_iso,
                now_iso,
            ),
        )
        dispatch_id = int(cur.lastrowid)

    tagged_message = f"[Dispatch #{dispatch_id}]\n{message_text}"
    buttons = [
        (f"SUP_CONFIRM:{dispatch_id}", "Confirm Full Order"),
        (f"SUP_DELAY:{dispatch_id}", "Partial / Delayed"),
        (f"SUP_OOS:{dispatch_id}", "Out of Stock"),
    ]
    send_res = send_whatsapp_message(
        to_phone=supplier_phone,
        body_text=tagged_message,
        buttons=buttons,
    )
    bot_status = "sent_to_supplier" if send_res.get("ok") else "send_failed"
    wamid = send_res.get("wa_message_id")

    conn.execute(
        """
        UPDATE warehouse_dispatches
        SET warehouse_phone = ?, wa_message_id = ?, bot_status = ?, sent_at = ?
        WHERE id = ?
        """,
        (supplier_phone, wamid, bot_status, now_iso if send_res.get("ok") else None, dispatch_id),
    )
    _log_wa_message(
        conn,
        dataset_id=dataset_id,
        dispatch_id=dispatch_id,
        direction="outbound",
        peer_role="supplier",
        phone=supplier_phone,
        wa_message_id=wamid,
        message_type="interactive",
        body_text=tagged_message,
        payload=send_res.get("payload") or {},
        delivery_status=send_res.get("delivery_status") or "failed",
    )
    if send_res.get("ok"):
        _insert_notification(
            conn,
            dataset_id=dataset_id,
            severity="info",
            title=f"WhatsApp Dispatch #{dispatch_id} Sent to Supplier",
            body=f"Sent {total_boxes} boxes (Rs {total_cost:,.0f}) to {supplier_phone} via {send_res['provider']}.",
            payload={"dispatch_id": dispatch_id, "wa_message_id": wamid, "provider": send_res["provider"]},
        )
    conn.commit()
    return get_whatsapp_status(conn)


def mark_dispatch_delivered(conn: sqlite3.Connection, dispatch_id: int) -> Dict[str, Any]:
    """Mark an approved/confirmed dispatch delivered and move units from on_order into current_stock."""
    row = conn.execute("SELECT * FROM warehouse_dispatches WHERE id = ?", (dispatch_id,)).fetchone()
    if not row:
        raise ValueError(f"Dispatch #{dispatch_id} not found.")
    row_d = dict(row)
    if row_d.get("bot_status") == "delivered":
        return get_whatsapp_status(conn)

    dataset_id = int(row_d["dataset_id"])
    items = json.loads(row_d.get("items_json") or "[]")
    now_iso = _now_iso()

    # Only add on_order first if supplier hasn't already confirmed on_order increment
    if row_d.get("bot_status") == "supplier_confirmed":
        _apply_on_order_delta(conn, dataset_id=dataset_id, items=items, mode="receive_delivered")
    else:
        for it in items:
            pid = it.get("product_id")
            units = int(it.get("units_needed") or 0)
            if not pid or units <= 0:
                continue
            inv = conn.execute(
                "SELECT current_stock FROM inventory WHERE dataset_id = ? AND product_id = ?",
                (dataset_id, pid),
            ).fetchone()
            if inv:
                conn.execute(
                    "UPDATE inventory SET current_stock = ?, updated_at = ? WHERE dataset_id = ? AND product_id = ?",
                    (float(inv["current_stock"] or 0.0) + units, now_iso, dataset_id, pid),
                )
                _recompute_single_product_decision(conn, dataset_id, pid)

    conn.execute(
        "UPDATE warehouse_dispatches SET bot_status = 'delivered', delivered_at = ? WHERE id = ?",
        (now_iso, dispatch_id),
    )
    _insert_notification(
        conn,
        dataset_id=dataset_id,
        severity="info",
        title=f"Dispatch #{dispatch_id} Received Into Stock",
        body=f"Added {row_d['total_boxes']} boxes from Warehouse Dispatch #{dispatch_id} to live inventory.",
        payload={"dispatch_id": dispatch_id},
    )
    _touch_sync(conn, dataset_id)
    conn.commit()
    return get_whatsapp_status(conn)


def _reply_outbound(
    conn: sqlite3.Connection,
    *,
    dataset_id: Optional[int],
    dispatch_id: Optional[int],
    peer_role: str,
    to_phone: str,
    body_text: str,
) -> Dict[str, Any]:
    res = send_whatsapp_message(to_phone=to_phone, body_text=body_text)
    _log_wa_message(
        conn,
        dataset_id=dataset_id,
        dispatch_id=dispatch_id,
        direction="outbound",
        peer_role=peer_role,
        phone=to_phone,
        wa_message_id=res.get("wa_message_id"),
        message_type="text",
        body_text=body_text,
        payload=res.get("payload") or {},
        delivery_status=res.get("delivery_status") or "sent",
    )
    return res


def _handle_owner_command(
    conn: sqlite3.Connection,
    *,
    sender_phone: str,
    text: str,
    button_id: Optional[str],
    prof: Dict[str, Any],
    dataset_id: Optional[int],
) -> Tuple[str, Optional[int]]:
    lang = prof.get("bot_language") or "en"
    raw = (text or "").strip()
    lower = raw.lower()

    # 1. Explicit approval button or text command -> sends approved dispatch to supplier
    approve_match = re.match(r"^(?:approve|ok|ha|yes)(?:\s+#?d?(\d+))?$", lower)
    if (button_id and button_id.startswith("APPROVE:")) or approve_match:
        target_id: Optional[int] = None
        if button_id and button_id.startswith("APPROVE:"):
            target_id = int(button_id.split(":", 1)[1])
        elif approve_match and approve_match.group(1):
            target_id = int(approve_match.group(1))
        elif dataset_id is not None:
            pend = conn.execute(
                """
                SELECT id FROM warehouse_dispatches
                WHERE dataset_id = ? AND bot_status IN ('pending_owner_approval', 'approved_pending_send')
                ORDER BY id DESC LIMIT 1
                """,
                (dataset_id,),
            ).fetchone()
            if pend:
                target_id = int(pend["id"])

        try:
            approve_and_send_dispatch(conn, dispatch_id=target_id, approval_channel="whatsapp_owner")
            sent_row = conn.execute(
                "SELECT id, total_boxes, total_cost, warehouse_phone FROM warehouse_dispatches ORDER BY id DESC LIMIT 1"
            ).fetchone()
            d_id = int(sent_row["id"]) if sent_row else 0
            boxes = int(sent_row["total_boxes"]) if sent_row else 0
            cost = float(sent_row["total_cost"]) if sent_row else 0.0
            wh_phone = sent_row["warehouse_phone"] if sent_row else prof.get("warehouse_phone")
            reply = (
                f"Approved Dispatch #{d_id}: Sent {boxes} boxes (Rs. {cost:,.0f}) to warehouse {wh_phone}."
                if lang == "en"
                else (
                    f"मंजूर (#D{d_id}): {boxes} बॉक्स (₹{cost:,.0f}) का ऑर्डर गोदाम {wh_phone} को भेज दिया गया।"
                    if lang == "hi"
                    else f"ଅନୁମୋଦିତ (#D{d_id}): {boxes} ବାକ୍ସ (₹{cost:,.0f}) ଅର୍ଡର ଗୋଦାମ {wh_phone} କୁ ପଠାଯାଇଛି।"
                )
            )
            return reply, d_id or None
        except ValueError as exc:
            return str(exc), target_id

    # 2. Hold / Cancel button or text
    hold_match = re.match(r"^(?:hold|cancel|skip)(?:\s+#?d?(\d+))?$", lower)
    if (button_id and button_id.startswith("HOLD:")) or hold_match:
        target_id = int(button_id.split(":", 1)[1]) if button_id and button_id.startswith("HOLD:") else None
        if target_id is None and dataset_id is not None:
            pend = conn.execute(
                "SELECT id FROM warehouse_dispatches WHERE dataset_id = ? AND bot_status = 'pending_owner_approval' ORDER BY id DESC LIMIT 1",
                (dataset_id,),
            ).fetchone()
            if pend:
                target_id = int(pend["id"])
        if target_id is not None:
            conn.execute(
                "UPDATE warehouse_dispatches SET bot_status = 'cancelled', status = 'cancelled' WHERE id = ?",
                (target_id,),
            )
            return f"Held Dispatch #{target_id}. No message was sent to the supplier.", target_id
        return "No pending approval draft to hold.", None

    # 3. Money Planner query: "BUY 15000" / "PLAN 25000" / "BUDGET:12" button
    budget_match = re.search(r"\b(?:buy|plan|budget)\b[^\d]*(\d+(?:,\d+)*(?:\.\d+)?)", lower)
    if (button_id and button_id.startswith("BUDGET:")) or budget_match:
        budget_val = float(budget_match.group(1).replace(",", "")) if budget_match else 25000.0
        plan = compute_purchase_plan(conn, budget=budget_val, subtract_dues=True)
        if not plan:
            return "Upload sales and inventory CSVs first to run Money Planner.", None
        if not plan["buy_now"]:
            return (
                f"Budget Rs. {budget_val:,.0f} (after Rs. {plan['dues_deducted']:,.0f} dues): "
                f"no packs fit inside effective Rs. {plan['effective_budget']:,.0f}.",
                None,
            )
        lines = "\n".join(
            f"{idx}. {it['product_name']}: {it['packs_ordered']} boxes (Rs. {it['total_cost']:,.0f})"
            for idx, it in enumerate(plan["buy_now"][:6], start=1)
        )
        return (
            f"Money Planner for Rs. {plan['budget']:,.0f} "
            f"(effective Rs. {plan['effective_budget']:,.0f}):\n{lines}\n"
            f"Total spend: Rs. {plan['spent']:,.0f} | Margin protected: Rs. {plan['total_margin_protected']:,.0f}\n"
            "Tap Send Budget Plan in Money Planner or reply APPROVE to send standard dispatch.",
            None,
        )

    # 4. Critical / Stock summary
    if any(k in lower for k in ("critical", "shortage", "status", "stock", "summary")):
        actions = query_actions(conn)
        if not actions:
            return "No active dataset loaded yet.", None
        urgent = [it for it in actions["items"] if it["status"] in ("Critical", "Reorder")]
        lines = "\n".join(
            f"• [{it['status']}] {it['product_name']} ({it['product_id']}): "
            f"{it['current_stock'] if it['current_stock'] is not None else 'NA'} pcs, order {it['recommended_order_qty']} pcs"
            for it in urgent[:5]
        )
        kpis = actions["kpis"]
        return (
            f"{prof['shop_name']} Stock Check: {kpis['critical_count']} Critical, "
            f"{kpis['reorder_count']} Reorder, {kpis['slow_dead_count']} Slow/Dead.\n"
            + (lines or "All active SKUs look healthy today."),
            None,
        )

    # 5. Dues check
    if "due" in lower or "udhaar" in lower:
        dues = [d for d in list_dues(conn) if not d["is_settled"]]
        to_pay = sum(float(d["amount"]) for d in dues if d["direction"] == "to_pay")
        to_collect = sum(float(d["amount"]) for d in dues if d["direction"] == "to_collect")
        return (
            f"Unsettled Dues ({len(dues)} entries): To Pay Rs. {to_pay:,.0f} | To Collect Rs. {to_collect:,.0f}.",
            None,
        )

    # 6. SKU lookup ("CHECK P001" / "PRICE Atta" / "P027")
    sku_q = re.sub(r"^(?:check|price|sku|find)\s+", "", raw, flags=re.IGNORECASE).strip()
    actions = query_actions(conn, lang=lang)
    if actions and sku_q:
        ql = sku_q.lower()
        hit = next(
            (
                it
                for it in actions["items"]
                if it["product_id"].lower() == ql or ql in it["product_name"].lower()
            ),
            None,
        )
        if hit:
            return build_template_explanation(hit, lang=lang), None

    return (
        "StockSaathi Bot Commands:\n"
        "• APPROVE — Send pending warehouse order\n"
        "• HOLD — Pause pending warehouse order\n"
        "• CRITICAL — List urgent shortages\n"
        "• BUY 15000 — Optimize packs for Rs 15,000 budget\n"
        "• CHECK P001 — Inspect SKU stock & order advice\n"
        "• DUES — Pending pay/collect totals",
        None,
    )


def _handle_supplier_reply(
    conn: sqlite3.Connection,
    *,
    sender_phone: str,
    text: str,
    button_id: Optional[str],
    prof: Dict[str, Any],
    dataset_id: Optional[int],
) -> Tuple[str, Optional[int]]:
    raw = (text or "").strip()
    lower = raw.lower()

    target_id: Optional[int] = None
    if button_id and ":" in button_id:
        try:
            target_id = int(button_id.split(":", 1)[1])
        except ValueError:
            target_id = None
    if target_id is None:
        id_m = re.search(r"#?d?(\d+)", raw, flags=re.IGNORECASE)
        if id_m:
            cand = conn.execute("SELECT id FROM warehouse_dispatches WHERE id = ?", (int(id_m.group(1)),)).fetchone()
            if cand:
                target_id = int(cand["id"])
    if target_id is None and dataset_id is not None:
        latest = conn.execute(
            """
            SELECT id FROM warehouse_dispatches
            WHERE dataset_id = ? AND bot_status IN ('sent_to_supplier', 'approved_pending_send', 'partial_backorder')
            ORDER BY id DESC LIMIT 1
            """,
            (dataset_id,),
        ).fetchone()
        if latest:
            target_id = int(latest["id"])

    if target_id is None:
        return "Thank you. No active StockSaathi warehouse dispatch is awaiting supplier confirmation.", None

    disp = dict(conn.execute("SELECT * FROM warehouse_dispatches WHERE id = ?", (target_id,)).fetchone())
    ds_id = int(disp["dataset_id"])
    eta_match = re.search(r"\b(20\d{2}-\d{2}-\d{2})\b", raw)
    eta_str = eta_match.group(1) if eta_match else disp.get("supplier_eta_date")
    now_iso = _now_iso()

    is_oos = (button_id and button_id.startswith("SUP_OOS:")) or any(
        k in lower for k in ("out of stock", "unavailable", "cannot supply", "oos", "reject")
    )
    is_delay = (button_id and button_id.startswith("SUP_DELAY:")) or any(
        k in lower for k in ("delay", "partial", "late", "shortage")
    )
    is_confirm = (button_id and button_id.startswith("SUP_CONFIRM:")) or any(
        k in lower for k in ("confirm", "dispatch", "accepted", "ok", "yes", "sending")
    )

    if is_oos:
        conn.execute(
            "UPDATE warehouse_dispatches SET bot_status = 'cancelled', supplier_notes = ? WHERE id = ?",
            (raw or "Supplier reported Out of Stock", target_id),
        )
        _insert_notification(
            conn,
            dataset_id=ds_id,
            severity="critical",
            title=f"Supplier OOS Alert on Dispatch #{target_id}",
            body=f"Warehouse ({sender_phone}) reported out-of-stock: {raw or 'SUP_OOS'}. Check alternate vendor.",
            payload={"dispatch_id": target_id, "supplier_reply": raw},
        )
        return (
            f"Noted Dispatch #{target_id} marked Out of Stock. {prof['shop_name']} has been alerted.",
            target_id,
        )

    if is_delay:
        conn.execute(
            """
            UPDATE warehouse_dispatches
            SET bot_status = 'partial_backorder', supplier_eta_date = COALESCE(?, supplier_eta_date),
                supplier_notes = ?
            WHERE id = ?
            """,
            (eta_str, raw or "Partial / delayed dispatch", target_id),
        )
        _insert_notification(
            conn,
            dataset_id=ds_id,
            severity="warning",
            title=f"Supplier Partial/Delay Update (#D{target_id})",
            body=f"Warehouse reply: {raw}" + (f" (New ETA: {eta_str})" if eta_str else ""),
            payload={"dispatch_id": target_id, "eta": eta_str},
        )
        return (
            f"Updated Dispatch #{target_id} status to Partial/Delayed"
            + (f" (ETA {eta_str})" if eta_str else "")
            + f". {prof['shop_name']} has been notified.",
            target_id,
        )

    if is_confirm or eta_str:
        was_already_confirmed = disp.get("bot_status") == "supplier_confirmed"
        items = json.loads(disp.get("items_json") or "[]")
        added_skus = 0
        if not was_already_confirmed:
            added_skus = _apply_on_order_delta(conn, dataset_id=ds_id, items=items, mode="add_on_order")

        conn.execute(
            """
            UPDATE warehouse_dispatches
            SET bot_status = 'supplier_confirmed',
                supplier_eta_date = COALESCE(?, supplier_eta_date),
                supplier_confirmed_at = ?,
                supplier_notes = ?
            WHERE id = ?
            """,
            (eta_str, now_iso, raw or "Confirmed by warehouse", target_id),
        )
        _insert_notification(
            conn,
            dataset_id=ds_id,
            severity="info",
            title=f"Warehouse Confirmed Dispatch #{target_id}",
            body=(
                f"Supplier confirmed {disp['total_boxes']} boxes for {prof['shop_name']}"
                + (f" (ETA {eta_str})" if eta_str else "")
                + f". Updated on-order quantities for {added_skus} SKUs."
            ),
            payload={"dispatch_id": target_id, "eta": eta_str, "on_order_skus": added_skus},
        )
        return (
            f"Confirmed! Dispatch #{target_id} ({disp['total_boxes']} boxes) logged"
            + (f" for delivery {eta_str}" if eta_str else "")
            + f". On-order stock updated for {prof['shop_name']}.",
            target_id,
        )

    conn.execute("UPDATE warehouse_dispatches SET supplier_notes = ? WHERE id = ?", (raw, target_id))
    return (
        f"Received supplier note on Dispatch #{target_id}. Reply CONFIRM YYYY-MM-DD, DELAY, or OOS to update status.",
        target_id,
    )


def handle_inbound_whatsapp(
    conn: sqlite3.Connection,
    *,
    sender_phone: str,
    text_body: str,
    button_id: Optional[str] = None,
    wa_message_id: Optional[str] = None,
    peer_hint: Optional[str] = None,
) -> Dict[str, Any]:
    """Process one inbound WhatsApp text or interactive button reply safely."""
    prof = get_shop_profile(conn)
    ds_id = get_active_dataset_id(conn)
    sender_norm = normalize_phone(sender_phone)
    owner_phone = prof.get("owner_whatsapp_phone") or ""
    supplier_phone = prof.get("warehouse_phone") or ""

    # Determine peer role cleanly (button_id prefix resolves shared-number sandbox demos cleanly)
    peer_role = "unknown"
    is_owner = phones_match(sender_norm, owner_phone)
    is_supplier = phones_match(sender_norm, supplier_phone)
    if button_id and button_id.startswith("SUP_") and (is_supplier or peer_hint == "supplier"):
        peer_role = "supplier"
    elif is_owner and is_supplier:
        peer_role = peer_hint if peer_hint in ("owner", "supplier") else "owner"
    elif is_owner:
        peer_role = "owner"
    elif is_supplier:
        peer_role = "supplier"

    _log_wa_message(
        conn,
        dataset_id=ds_id,
        dispatch_id=None,
        direction="inbound",
        peer_role=peer_role,
        phone=sender_norm or sender_phone,
        wa_message_id=wa_message_id,
        message_type="interactive" if button_id else "text",
        body_text=text_body or button_id or "",
        payload={"button_id": button_id, "text": text_body},
        delivery_status="received",
    )

    if peer_role == "unknown":
        reply_text = (
            "Unrecognized WhatsApp number. Register this number as Owner WhatsApp or Warehouse WhatsApp in StockSaathi Store Settings."
        )
        _reply_outbound(
            conn,
            dataset_id=ds_id,
            dispatch_id=None,
            peer_role="unknown",
            to_phone=sender_norm or sender_phone,
            body_text=reply_text,
        )
        conn.commit()
        return {"handled": False, "peer_role": "unknown", "reply_text": reply_text}

    if peer_role == "owner":
        reply_text, d_id = _handle_owner_command(
            conn,
            sender_phone=sender_norm,
            text=text_body,
            button_id=button_id,
            prof=prof,
            dataset_id=ds_id,
        )
    else:
        reply_text, d_id = _handle_supplier_reply(
            conn,
            sender_phone=sender_norm,
            text=text_body,
            button_id=button_id,
            prof=prof,
            dataset_id=ds_id,
        )

    _reply_outbound(
        conn,
        dataset_id=ds_id,
        dispatch_id=d_id,
        peer_role=peer_role,
        to_phone=sender_norm,
        body_text=reply_text,
    )
    conn.commit()
    return {
        "handled": True,
        "peer_role": peer_role,
        "dispatch_id": d_id,
        "reply_text": reply_text,
        "status": get_whatsapp_status(conn),
    }


def process_meta_webhook_payload(conn: sqlite3.Connection, payload: Dict[str, Any]) -> Dict[str, Any]:
    """Parse official Meta WhatsApp Cloud API webhook notification JSON."""
    messages_processed = 0
    statuses_updated = 0
    replies: List[Dict[str, Any]] = []

    for entry in payload.get("entry") or []:
        for change in entry.get("changes") or []:
            value = change.get("value") or {}

            # 1. Delivery & Read Receipts
            for st in value.get("statuses") or []:
                wamid = st.get("id")
                status_val = st.get("status")
                if wamid and status_val:
                    cur = conn.execute(
                        "UPDATE whatsapp_messages SET delivery_status = ? WHERE wa_message_id = ?",
                        (str(status_val), str(wamid)),
                    )
                    statuses_updated += int(cur.rowcount or 0)

            # 2. Inbound Messages (text or interactive reply buttons)
            for msg in value.get("messages") or []:
                sender = msg.get("from") or ""
                wamid = msg.get("id")
                mtype = msg.get("type")
                text_body = ""
                button_id: Optional[str] = None

                if mtype == "text":
                    text_body = ((msg.get("text") or {}).get("body")) or ""
                elif mtype == "interactive":
                    inter = msg.get("interactive") or {}
                    btn_rep = inter.get("button_reply") or {}
                    list_rep = inter.get("list_reply") or {}
                    button_id = btn_rep.get("id") or list_rep.get("id")
                    text_body = btn_rep.get("title") or list_rep.get("title") or (button_id or "")
                elif mtype == "button":
                    btn = msg.get("button") or {}
                    button_id = btn.get("payload")
                    text_body = btn.get("text") or (button_id or "")
                else:
                    text_body = f"[{mtype or 'message'}]"

                res = handle_inbound_whatsapp(
                    conn,
                    sender_phone=str(sender),
                    text_body=text_body,
                    button_id=button_id,
                    wa_message_id=wamid,
                )
                replies.append({"sender": sender, "peer_role": res["peer_role"], "reply_text": res["reply_text"]})
                messages_processed += 1

    if statuses_updated > 0:
        _touch_sync(conn, get_active_dataset_id(conn))
        conn.commit()

    return {
        "ok": True,
        "messages_processed": messages_processed,
        "statuses_updated": statuses_updated,
        "replies": replies,
    }


def get_whatsapp_status(conn: sqlite3.Connection) -> Dict[str, Any]:
    """Return full WhatsApp Bot state: config status, active dispatches, and audit thread."""
    prof = get_shop_profile(conn)
    ds_id = get_active_dataset_id(conn)
    dispatches: List[Dict[str, Any]] = []
    messages: List[Dict[str, Any]] = []
    if ds_id is not None:
        d_rows = conn.execute(
            """
            SELECT id, dataset_id, shop_name, owner_name, state, warehouse_phone,
                   message_text, total_boxes, total_cost, status, bot_status,
                   wa_message_id, supplier_eta_date, approval_channel,
                   supplier_notes, sent_at, supplier_confirmed_at, delivered_at,
                   created_at, approved_at, items_json
            FROM warehouse_dispatches
            WHERE dataset_id = ?
            ORDER BY id DESC LIMIT 12
            """,
            (ds_id,),
        ).fetchall()
        for r in d_rows:
            rd = dict(r)
            rd["items"] = json.loads(rd.pop("items_json", "[]") or "[]")
            dispatches.append(rd)

        m_rows = conn.execute(
            """
            SELECT id, dataset_id, dispatch_id, direction, peer_role, phone,
                   wa_message_id, message_type, body_text, delivery_status, created_at
            FROM whatsapp_messages
            WHERE dataset_id = ? OR dataset_id IS NULL
            ORDER BY id DESC LIMIT 40
            """,
            (ds_id,),
        ).fetchall()
        messages = [dict(m) for m in m_rows]
    else:
        m_rows = conn.execute(
            """
            SELECT id, dataset_id, dispatch_id, direction, peer_role, phone,
                   wa_message_id, message_type, body_text, delivery_status, created_at
            FROM whatsapp_messages
            ORDER BY id DESC LIMIT 40
            """
        ).fetchall()
        messages = [dict(m) for m in m_rows]

    return {
        "provider": settings.resolved_whatsapp_provider,
        "meta_configured": settings.resolved_whatsapp_provider == "meta_cloud",
        "owner_whatsapp_phone": prof.get("owner_whatsapp_phone") or "",
        "warehouse_phone": prof.get("warehouse_phone") or "",
        "whatsapp_opt_in": bool(prof.get("whatsapp_opt_in")),
        "bot_language": prof.get("bot_language") or "en",
        "auto_sent": False,
        "dispatches": dispatches,
        "messages": list(reversed(messages)),
    }
