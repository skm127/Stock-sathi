"""WhatsApp transport adapter for Meta Cloud API v21+ and offline Sandbox mode.

Works completely offline with zero external credentials in `sandbox` mode so
unit tests and hackathon demos run deterministically without network access.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import uuid
from typing import Any, Dict, List, Optional, Tuple

import httpx

from app.config import settings


def normalize_phone(raw: str | None) -> str:
    """Normalize Indian/E.164 phone numbers into digits-only with 91 country prefix."""
    digits = re.sub(r"\D", "", raw or "")
    if not digits or len(digits) < 7:
        return ""
    if len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if len(digits) == 10:
        return "91" + digits
    return digits


def phones_match(a: str | None, b: str | None) -> bool:
    """Return True if both phone strings normalize to the same non-empty WhatsApp number."""
    na = normalize_phone(a)
    nb = normalize_phone(b)
    return bool(na and nb and na == nb)


def verify_meta_webhook_signature(
    raw_body: bytes,
    signature_header: Optional[str],
    app_secret: Optional[str] = None,
) -> bool:
    """Verify Meta X-Hub-Signature-256 HMAC SHA-256 digest when app_secret is set."""
    secret = (app_secret if app_secret is not None else settings.whatsapp_app_secret) or ""
    if not secret:
        # No app secret configured -> allow sandbox/dev webhook tests
        return True
    if not signature_header or not signature_header.startswith("sha256="):
        return False
    expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    provided = signature_header[len("sha256=") :].strip()
    return hmac.compare_digest(expected, provided)


def build_meta_payload(
    *,
    to_phone: str,
    body_text: str,
    buttons: Optional[List[Tuple[str, str]]] = None,
    template_name: Optional[str] = None,
    template_lang: str = "en",
    template_params: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Construct Meta WhatsApp Cloud API request JSON."""
    to_norm = normalize_phone(to_phone)
    if template_name:
        components = []
        if template_params:
            components.append(
                {
                    "type": "body",
                    "parameters": [{"type": "text", "text": str(p)} for p in template_params],
                }
            )
        return {
            "messaging_product": "whatsapp",
            "to": to_norm,
            "type": "template",
            "template": {
                "name": template_name,
                "language": {"code": template_lang},
                "components": components,
            },
        }

    if buttons:
        action_buttons = [
            {
                "type": "reply",
                "reply": {"id": str(btn_id)[:256], "title": str(label)[:20]},
            }
            for btn_id, label in buttons[:3]
        ]
        return {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": to_norm,
            "type": "interactive",
            "interactive": {
                "type": "button",
                "body": {"text": body_text[:1024]},
                "action": {"buttons": action_buttons},
            },
        }

    return {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": to_norm,
        "type": "text",
        "text": {"preview_url": False, "body": body_text[:4096]},
    }


def send_whatsapp_message(
    *,
    to_phone: str,
    body_text: str,
    buttons: Optional[List[Tuple[str, str]]] = None,
    template_name: Optional[str] = None,
    template_lang: str = "en",
    template_params: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Dispatch message via Meta Cloud API when configured, or Sandbox simulator offline."""
    to_norm = normalize_phone(to_phone)
    if not to_norm:
        return {
            "provider": settings.resolved_whatsapp_provider,
            "ok": False,
            "wa_message_id": None,
            "delivery_status": "failed",
            "error": "Missing or invalid recipient WhatsApp phone number.",
            "payload": {},
        }

    payload = build_meta_payload(
        to_phone=to_norm,
        body_text=body_text,
        buttons=buttons,
        template_name=template_name,
        template_lang=template_lang,
        template_params=template_params,
    )
    provider = settings.resolved_whatsapp_provider

    if provider != "meta_cloud":
        wamid = f"wamid.sandbox.{uuid.uuid4().hex[:14]}"
        return {
            "provider": "sandbox",
            "ok": True,
            "wa_message_id": wamid,
            "delivery_status": "sent",
            "error": None,
            "payload": payload,
        }

    url = (
        f"https://graph.facebook.com/{settings.whatsapp_graph_api_version}/"
        f"{settings.whatsapp_phone_number_id}/messages"
    )
    headers = {
        "Authorization": f"Bearer {settings.whatsapp_access_token}",
        "Content-Type": "application/json",
    }
    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.post(url, json=payload, headers=headers)
        if 200 <= resp.status_code < 300:
            data = resp.json()
            msgs = data.get("messages") or []
            wamid = msgs[0].get("id") if msgs else None
            return {
                "provider": "meta_cloud",
                "ok": True,
                "wa_message_id": wamid,
                "delivery_status": "sent",
                "error": None,
                "payload": payload,
                "response": data,
            }
        return {
            "provider": "meta_cloud",
            "ok": False,
            "wa_message_id": None,
            "delivery_status": "failed",
            "error": f"Meta API {resp.status_code}: {resp.text[:300]}",
            "payload": payload,
        }
    except Exception as exc:
        return {
            "provider": "meta_cloud",
            "ok": False,
            "wa_message_id": None,
            "delivery_status": "failed",
            "error": str(exc),
            "payload": payload,
        }
