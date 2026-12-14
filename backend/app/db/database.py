"""SQLite connection management and schema initialization."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Optional

from app.config import settings

SCHEMA_PATH = Path(__file__).resolve().with_name("schema.sql")


def get_connection(db_path: Optional[Path] = None) -> sqlite3.Connection:
    """Open a configured SQLite connection with row dictionary access."""
    target = db_path or settings.db_path
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    return conn


def init_db(db_path: Optional[Path] = None) -> None:
    """Create all schema tables and indexes idempotently."""
    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
    conn = get_connection(db_path)
    try:
        conn.executescript(schema_sql)
        cols = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(forecasts)").fetchall()
        }
        if "daily_forecast_json" not in cols:
            conn.execute("ALTER TABLE forecasts ADD COLUMN daily_forecast_json TEXT")
        ds_cols = {row["name"] for row in conn.execute("PRAGMA table_info(datasets)").fetchall()}
        if "auto_sync_at" not in ds_cols:
            conn.execute("ALTER TABLE datasets ADD COLUMN auto_sync_at TEXT")
        inv_cols = {row["name"] for row in conn.execute("PRAGMA table_info(inventory)").fetchall()}
        if "mrp" not in inv_cols:
            conn.execute("ALTER TABLE inventory ADD COLUMN mrp REAL")
        if "prev_unit_cost" not in inv_cols:
            conn.execute("ALTER TABLE inventory ADD COLUMN prev_unit_cost REAL")
        if "expiry_date" not in inv_cols:
            conn.execute("ALTER TABLE inventory ADD COLUMN expiry_date TEXT")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS price_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                dataset_id INTEGER NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
                product_id TEXT NOT NULL,
                old_cost REAL,
                new_cost REAL NOT NULL,
                mrp REAL,
                recorded_at TEXT NOT NULL,
                source TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS shop_profiles (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                owner_name TEXT NOT NULL DEFAULT 'Shop Owner',
                shop_name TEXT NOT NULL DEFAULT 'StockSaathi Store',
                state TEXT NOT NULL DEFAULT 'Odisha',
                warehouse_phone TEXT NOT NULL DEFAULT '',
                owner_whatsapp_phone TEXT NOT NULL DEFAULT '',
                whatsapp_opt_in INTEGER NOT NULL DEFAULT 0,
                bot_language TEXT NOT NULL DEFAULT 'en',
                password_hash TEXT NOT NULL DEFAULT '',
                active_role TEXT NOT NULL DEFAULT 'owner',
                updated_at TEXT NOT NULL
            )
            """
        )
        sp_cols = {row["name"] for row in conn.execute("PRAGMA table_info(shop_profiles)").fetchall()}
        if "owner_whatsapp_phone" not in sp_cols:
            conn.execute("ALTER TABLE shop_profiles ADD COLUMN owner_whatsapp_phone TEXT NOT NULL DEFAULT ''")
        if "whatsapp_opt_in" not in sp_cols:
            conn.execute("ALTER TABLE shop_profiles ADD COLUMN whatsapp_opt_in INTEGER NOT NULL DEFAULT 0")
        if "bot_language" not in sp_cols:
            conn.execute("ALTER TABLE shop_profiles ADD COLUMN bot_language TEXT NOT NULL DEFAULT 'en'")

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS warehouse_dispatches (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                dataset_id INTEGER NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
                shop_name TEXT NOT NULL,
                owner_name TEXT NOT NULL,
                state TEXT NOT NULL,
                warehouse_phone TEXT NOT NULL DEFAULT '',
                message_text TEXT NOT NULL,
                total_boxes INTEGER NOT NULL DEFAULT 0,
                total_cost REAL NOT NULL DEFAULT 0.0,
                status TEXT NOT NULL DEFAULT 'approved_whatsapp',
                items_json TEXT NOT NULL DEFAULT '[]',
                wa_message_id TEXT,
                supplier_eta_date TEXT,
                approval_channel TEXT NOT NULL DEFAULT 'web_ui',
                bot_status TEXT NOT NULL DEFAULT 'draft',
                supplier_notes TEXT NOT NULL DEFAULT '',
                sent_at TEXT,
                supplier_confirmed_at TEXT,
                delivered_at TEXT,
                created_at TEXT NOT NULL,
                approved_at TEXT NOT NULL
            )
            """
        )
        wd_cols = {row["name"] for row in conn.execute("PRAGMA table_info(warehouse_dispatches)").fetchall()}
        for col_sql in [
            ("items_json", "TEXT NOT NULL DEFAULT '[]'"),
            ("wa_message_id", "TEXT"),
            ("supplier_eta_date", "TEXT"),
            ("approval_channel", "TEXT NOT NULL DEFAULT 'web_ui'"),
            ("bot_status", "TEXT NOT NULL DEFAULT 'draft'"),
            ("supplier_notes", "TEXT NOT NULL DEFAULT ''"),
            ("sent_at", "TEXT"),
            ("supplier_confirmed_at", "TEXT"),
            ("delivered_at", "TEXT"),
        ]:
            if col_sql[0] not in wd_cols:
                conn.execute(f"ALTER TABLE warehouse_dispatches ADD COLUMN {col_sql[0]} {col_sql[1]}")

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS whatsapp_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                dataset_id INTEGER REFERENCES datasets(id) ON DELETE CASCADE,
                dispatch_id INTEGER REFERENCES warehouse_dispatches(id) ON DELETE CASCADE,
                direction TEXT NOT NULL CHECK (direction IN ('outbound', 'inbound')),
                peer_role TEXT NOT NULL CHECK (peer_role IN ('owner', 'supplier', 'unknown')),
                phone TEXT NOT NULL,
                wa_message_id TEXT,
                message_type TEXT NOT NULL DEFAULT 'text',
                body_text TEXT NOT NULL,
                payload_json TEXT NOT NULL DEFAULT '{}',
                delivery_status TEXT NOT NULL DEFAULT 'queued',
                created_at TEXT NOT NULL
            )
            """
        )
        conn.commit()
    finally:
        conn.close()


@contextmanager
def db_session(db_path: Optional[Path] = None) -> Iterator[sqlite3.Connection]:
    """Yield an auto-committing/rolling-back SQLite connection."""
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_active_dataset_id(conn: sqlite3.Connection) -> Optional[int]:
    """Return the currently active dataset_id or None if nothing is loaded yet."""
    row = conn.execute(
        "SELECT id FROM datasets WHERE is_active = 1 ORDER BY id DESC LIMIT 1"
    ).fetchone()
    return int(row["id"]) if row else None
