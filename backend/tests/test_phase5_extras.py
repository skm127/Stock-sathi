"""Phase 5 tests: Money Leak Meter, Sales Growth, Events, Stock CRUD, Dues, Role Guard, Agent."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.db.database import init_db
from app.main import app


@pytest.fixture()
def client_and_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "test_phase5.db"
    monkeypatch.setattr(settings, "stocksaathi_db_path", str(db_file))
    monkeypatch.setattr(settings, "nvidia_api_key", "")
    monkeypatch.setattr(settings, "llm_api_key", "")
    init_db(db_file)
    with TestClient(app) as tc:
        yield tc, db_file


def test_money_leak_sales_summary_and_events(client_and_db) -> None:
    client, _ = client_and_db
    assert client.post("/upload/sample").status_code == 200

    # 1. Money Leak Meter
    leak = client.get("/money-leak").json()
    assert leak["is_estimate"] is True
    assert leak["margin_at_risk"] > 0
    assert leak["cash_stuck_in_slow"] > 0
    assert leak["estimated_missed_sales"] > 0  # From P020 stockout zero-run

    # 2. My Sales Growth Dashboard
    sales = client.get("/sales-summary").json()
    assert len(sales["weekly"]) >= 8
    assert len(sales["monthly"]) >= 8
    assert len(sales["rising_products"]) >= 3
    assert len(sales["falling_products"]) >= 3
    assert sales["summary_text"]

    # 3. Tell It What's Coming: historical festival vs owner estimate
    ev_hist = client.post(
        "/events",
        json={
            "name": "Diwali",
            "start_date": "2026-12-20",
            "end_date": "2026-12-25",
            "uplift_pct": 99.0,
        },
    )
    assert ev_hist.status_code == 200
    ev1 = ev_hist.json()
    assert ev1["source"] == "historical"

    ev_owner = client.post(
        "/events",
        json={
            "name": "Local Wedding Week",
            "start_date": "2026-12-26",
            "end_date": "2026-12-30",
            "uplift_pct": 35.0,
        },
    )
    assert ev_owner.status_code == 200
    ev2 = ev_owner.json()
    assert ev2["source"] == "owner_estimate"
    assert ev2["uplift_pct"] == 35.0

    # Clean up events
    assert client.delete(f"/events/{ev1['id']}").status_code == 200
    assert client.delete(f"/events/{ev2['id']}").status_code == 200


def test_stock_crud_archive_keeps_history_and_role_redaction(client_and_db) -> None:
    client, db_file = client_and_db
    assert client.post("/upload/sample").status_code == 200

    # Add brand new SKU + resolve unknown P999
    assert (
        client.post(
            "/stock",
            json={
                "product_id": "P051",
                "product_name": "Fresh Paneer 200g",
                "category": "Dairy",
                "pack_size": 10,
                "current_stock": 20,
                "reorder_level": 15,
                "unit_cost": 70,
                "lead_time_days": 2,
            },
        ).status_code
        == 200
    )
    # Receive stock on P027 (+24 units: 40 -> 64)
    upd = client.patch("/stock/P027", json={"add_received_qty": 24}).json()
    assert upd["current_stock"] == 64

    # Archive P021: removed from /actions, sales history preserved in sales_daily
    assert client.delete("/stock/P021").status_code == 200
    act_owner = client.get("/actions").json()
    pids = {i["product_id"] for i in act_owner["items"]}
    assert "P051" in pids
    assert "P021" not in pids

    conn = sqlite3.connect(str(db_file))
    hist_cnt = conn.execute(
        "SELECT COUNT(*) FROM sales_daily WHERE product_id = 'P021'"
    ).fetchone()[0]
    conn.close()
    assert hist_cnt > 0

    # Employee role login + server-side cost/margin redaction
    login_emp = client.post("/login", json={"role": "employee"}).json()
    assert login_emp["role"] == "employee"

    act_emp = client.get("/actions?role=employee").json()
    assert act_emp["kpis"]["margin_at_risk"] == 0.0
    assert act_emp["kpis"]["recommended_order_spend"] == 0.0
    for item in act_emp["items"]:
        assert item["unit_cost"] == 0.0
        assert item["margin_per_unit"] == 0.0
        assert item["order_cost"] == 0.0


def test_dues_planner_subtraction_and_autonomous_agent(client_and_db) -> None:
    client, _ = client_and_db
    assert client.post("/upload/sample").status_code == 200

    due_pay = client.post(
        "/dues",
        json={
            "party_name": "Metro Wholesale",
            "direction": "to_pay",
            "amount": 5000,
            "due_date": "2026-12-16",
        },
    ).json()
    assert due_pay["direction"] == "to_pay"

    # Planner subtracting dues deducts 5,000 from 25,000 -> 20,000 usable budget
    plan = client.post("/plan", json={"budget": 25000, "subtract_dues": True}).json()
    assert plan["dues_deducted"] == 5000.0
    assert plan["effective_budget"] == 20000.0
    assert plan["spent"] <= 20000.0

    # Mark due settled
    assert client.patch(f"/dues/{due_pay['id']}", json={"is_settled": True}).json()["is_settled"] is True

    # Shortage report & Autonomous Agent ("Run check now")
    assert client.post("/stock/P027/shortage", json={"note": "Empty shelf"}).status_code == 200
    agent_res = client.post("/agent/run").json()
    assert agent_res["alerts_created"] >= 1
    notifs = client.get("/notifications").json()
    assert len(notifs) >= 2
    draft = next(n for n in notifs if n["payload"].get("type") == "draft_purchase_list")
    assert draft["payload"]["auto_ordered"] is False


def test_festive_timeline_and_weekday_patterns(client_and_db) -> None:
    client, _ = client_and_db
    assert client.post("/upload/sample").status_code == 200

    # 1. State-aware 2027 Odisha festive timelines & stocks needed
    fest = client.get("/festive-timeline")
    assert fest.status_code == 200
    fpayload = fest.json()
    assert fpayload["state"] == "Odisha"
    assert "panchang" in fpayload["planning_disclaimer"].lower()
    names = [e["name"] for e in fpayload["events"]]
    for expected_name in [
        "Makar Sankranti",
        "Eid-ul-Fitr",
        "Dola Purnima and Holi",
        "Pana Sankranti",
        "Raja",
        "Rath Yatra",
        "Raksha Bandhan",
        "Ganesh Puja and Nuakhai",
        "Durga Puja and Dussehra",
        "Diwali",
        "Kartika Purnima",
        "Winter Wellness Peak",
    ]:
        assert expected_name in names

    makar = next(e for e in fpayload["events"] if e["name"] == "Makar Sankranti")
    assert makar["order_by_date"] == "2026-12-31"

    # Check stock calculation fields and honest historical vs estimate attribution
    diwali = next(e for e in fpayload["events"] if e["name"] == "Diwali")
    assert diwali["order_by_date"]
    assert len(diwali["stocks_needed"]) >= 5
    for item in diwali["stocks_needed"]:
        assert item["extra_boxes_to_order"] >= 0
        assert item["extra_units_to_order"] >= 0
        assert item["source"] in {"historical", "category_estimate", "owner_estimate"}
        assert item["estimated_cost"] >= 0.0

    # 2. Shop-level weekday pattern & unusual changes feed
    summary = client.get("/sales-summary").json()
    assert len(summary["weekday_pattern"]) == 7
    days = [d["day"] for d in summary["weekday_pattern"]]
    assert days == ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    assert len(summary["unusual_changes"]) >= 3
    flagged_pids = {u["product_id"] for u in summary["unusual_changes"]}
    assert {"P018", "P019", "P020"}.issubset(flagged_pids)

    # 3. Product-level weekday rhythm (P001 weekend peak)
    p001 = client.get("/products/P001").json()
    assert len(p001["weekday_pattern"]) == 7
    sat = next(d for d in p001["weekday_pattern"] if d["day"] == "Sat")
    sun = next(d for d in p001["weekday_pattern"] if d["day"] == "Sun")
    assert sat["vs_avg_pct"] > 15.0
    assert sun["vs_avg_pct"] > 15.0


def test_owner_login_state_festivals_price_watch_and_warehouse_dispatch(client_and_db) -> None:
    client, _ = client_and_db
    assert client.post("/upload/sample").status_code == 200

    # 1. Owner login saves name, shop, state & password and triggers state festival shift
    login_tn = client.post(
        "/login",
        json={
            "role": "owner",
            "owner_name": "Karthik Sundaram",
            "shop_name": "Kaveri Mart",
            "state": "Tamil Nadu",
            "warehouse_phone": "919876543210",
            "password": "my-secret-password",
        },
    )
    assert login_tn.status_code == 200
    assert login_tn.json()["state"] == "Tamil Nadu"
    assert login_tn.json()["shop_name"] == "Kaveri Mart"

    # Wrong password rejected when verify_existing=True
    bad_pw = client.post(
        "/login",
        json={
            "role": "owner",
            "password": "wrong",
            "verify_existing": True,
        },
    )
    assert bad_pw.status_code == 401

    tn_fest = client.get("/festive-timeline").json()
    assert tn_fest["state"] == "Tamil Nadu"
    tn_names = {e["name"] for e in tn_fest["events"]}
    assert "Pongal" in tn_names
    assert "Raja" not in tn_names

    # Switch state to Odisha and verify real-time update
    client.post(
        "/login",
        json={
            "role": "owner",
            "owner_name": "Ramesh Mohanty",
            "shop_name": "Mohanty Kirana",
            "state": "Odisha",
            "warehouse_phone": "919876543210",
        },
    )
    od_fest = client.get("/festive-timeline").json()
    assert od_fest["state"] == "Odisha"
    assert any(e["name"] == "Raja" for e in od_fest["events"])

    # 2. Price Watch, Margin Guard (never > MRP), Buy Early/Small Lots & Expiry
    pw_before = client.get("/price-watch").json()
    assert pw_before["as_of_date"] == "2026-12-13"
    assert "A trend is not a price forecast." in pw_before["disclaimers"]
    assert "National averages can differ from local mandi rates." in pw_before["disclaimers"]

    # Raise supplier cost on Madhur Pure Sugar 1kg (P037) with strict MRP ceiling
    p037_old = next(i for i in pw_before["items"] if i["product_id"] == "P037")
    strict_mrp = round(p037_old["selling_price"] + 2.0, 2)
    higher_cost = round(p037_old["unit_cost"] * 1.25, 2)
    assert (
        client.patch(
            "/stock/P037",
            json={"unit_cost": higher_cost, "mrp": strict_mrp},
        ).status_code
        == 200
    )

    pw_after = client.get("/price-watch").json()
    p037_new = next(i for i in pw_after["items"] if i["product_id"] == "P037")
    assert p037_new["cost_change_pct"] >= 20.0
    assert p037_new["suggested_selling_price"] is not None
    assert p037_new["suggested_selling_price"] <= strict_mrp
    assert p037_new["buy_signal"] == "buy_early"

    # 3. Auto Warehouse WhatsApp Dispatch Plan & 1-Tap Owner Approval
    disp = client.get("/warehouse-dispatch").json()
    assert disp["shop_name"] == "Mohanty Kirana"
    assert disp["owner_name"] == "Ramesh Mohanty"
    assert disp["state"] == "Odisha"
    assert disp["auto_sent"] is False
    assert "Deliver on or before:" in disp["message_text"]
    assert "919876543210" in disp["wa_me_url"]
    assert disp["total_items"] > 0

    approved = client.post("/warehouse-dispatch/approve").json()
    assert approved["last_approved_at"] is not None
    assert len(approved["recent_dispatches"]) >= 1
    assert approved["recent_dispatches"][0]["status"] == "approved_whatsapp"


def test_expiry_pauses_reorders_and_surfaces_clearance(client_and_db) -> None:
    client, _ = client_and_db
    assert client.post("/upload/sample").status_code == 200

    # Set near-term expiry date (8 days from Dec 14 -> Dec 22) + surplus stock on P027
    assert (
        client.patch(
            "/stock/P027",
            json={"current_stock": 240, "expiry_date": "2026-12-22"},
        ).status_code
        == 200
    )

    actions = client.get("/actions").json()
    p027 = next(i for i in actions["items"] if i["product_id"] == "P027")
    assert p027["recommended_order_qty"] == 0
    assert p027["days_to_expiry"] is not None and p027["days_to_expiry"] <= 8

    pw = client.get("/price-watch").json()
    exp_pids = {e["product_id"]: e for e in pw["expiry_alerts"]}
    assert "P027" in exp_pids
    assert exp_pids["P027"]["at_risk_units"] >= 0
    assert exp_pids["P027"]["rescue_price"] > 0

    disp = client.get("/warehouse-dispatch").json()
    assert not any(it["product_id"] == "P027" for it in disp["items"])
    assert any("Taaza Milk" in name for name in disp["paused_expiring_items"])


def test_regression_expiry_false_positives_and_weekday_insufficient_data(
    client_and_db, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _ = client_and_db
    assert client.post("/upload/sample").status_code == 200

    # P021 (720d shelf life, zero daily demand sentinel 999) must not trigger false expiry alert;
    # any idle zero-demand item flagged must genuinely be short-shelf-life perishable (<=180d) or explicitly expiring
    pw = client.get("/price-watch").json()
    exp_pids = {e["product_id"]: e for e in pw["expiry_alerts"]}
    assert "P021" not in exp_pids
    assert all(
        e["days_of_cover"] < 900.0
        or e["days_to_expiry"] is not None
        or (e["shelf_life_days"] is not None and e["shelf_life_days"] <= 180)
        for e in pw["expiry_alerts"]
    )

    # P046 (<14d history) must withhold weekday_pattern so no misleading peak day renders
    p046 = client.get("/products/P046?days=30").json()
    assert p046["item"]["forecast_allowed"] is False
    assert p046["weekday_pattern"] == []

    # Vercel serverless filesystem requires writable /tmp SQLite fallback
    from app.config import Settings

    monkeypatch.setenv("VERCEL", "1")
    vercel_settings = Settings()
    assert vercel_settings.stocksaathi_db_path == "/tmp/stocksaathi.db"




