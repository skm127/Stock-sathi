PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS datasets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    created_at TEXT NOT NULL,
    has_sales INTEGER NOT NULL DEFAULT 0,
    has_inventory INTEGER NOT NULL DEFAULT 0,
    has_products INTEGER NOT NULL DEFAULT 0,
    last_sales_date TEXT,
    auto_sync_at TEXT,
    is_active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS upload_batches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    dataset_id INTEGER NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    file_type TEXT NOT NULL CHECK (file_type IN ('sales', 'inventory', 'products')),
    filename TEXT NOT NULL,
    column_mapping_json TEXT NOT NULL,
    rows_read INTEGER NOT NULL,
    accepted_count INTEGER NOT NULL,
    flagged_count INTEGER NOT NULL,
    rejected_count INTEGER NOT NULL,
    raw_sales_value REAL NOT NULL DEFAULT 0.0,
    loaded_sales_value REAL NOT NULL DEFAULT 0.0,
    rejected_sales_value REAL NOT NULL DEFAULT 0.0,
    qty_times_price_value REAL NOT NULL DEFAULT 0.0,
    status TEXT NOT NULL CHECK (status IN ('loaded', 'blocked')),
    block_reason TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS upload_row_issues (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id INTEGER NOT NULL REFERENCES upload_batches(id) ON DELETE CASCADE,
    row_number INTEGER NOT NULL,
    disposition TEXT NOT NULL CHECK (disposition IN ('accepted', 'flagged', 'rejected')),
    issue_codes_json TEXT NOT NULL,
    reason TEXT NOT NULL,
    raw_row_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS products (
    dataset_id INTEGER NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    product_id TEXT NOT NULL,
    product_name TEXT NOT NULL,
    category TEXT NOT NULL,
    pack_size INTEGER NOT NULL DEFAULT 1,
    shelf_life_days INTEGER,
    launch_date TEXT,
    is_unknown_placeholder INTEGER NOT NULL DEFAULT 0,
    is_archived INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (dataset_id, product_id)
);

CREATE TABLE IF NOT EXISTS inventory (
    dataset_id INTEGER NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    product_id TEXT NOT NULL,
    current_stock REAL,
    reorder_level REAL NOT NULL DEFAULT 0.0,
    unit_cost REAL NOT NULL DEFAULT 0.0,
    lead_time_days INTEGER NOT NULL DEFAULT 7,
    lead_time_assumed INTEGER NOT NULL DEFAULT 0,
    stock_is_negative INTEGER NOT NULL DEFAULT 0,
    on_order_qty INTEGER NOT NULL DEFAULT 0,
    mrp REAL,
    prev_unit_cost REAL,
    expiry_date TEXT,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (dataset_id, product_id)
);

CREATE TABLE IF NOT EXISTS sales_raw (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    dataset_id INTEGER NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    batch_id INTEGER NOT NULL REFERENCES upload_batches(id) ON DELETE CASCADE,
    row_number INTEGER NOT NULL,
    date TEXT NOT NULL,
    product_id TEXT NOT NULL,
    quantity REAL NOT NULL,
    selling_price REAL NOT NULL,
    sales_value REAL NOT NULL,
    transaction_id TEXT,
    disposition TEXT NOT NULL CHECK (disposition IN ('accepted', 'flagged')),
    is_duplicate_skipped INTEGER NOT NULL DEFAULT 0,
    value_mismatch INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS sales_daily (
    dataset_id INTEGER NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    product_id TEXT NOT NULL,
    date TEXT NOT NULL,
    quantity_sold REAL NOT NULL,
    net_quantity REAL NOT NULL,
    revenue REAL NOT NULL,
    avg_selling_price REAL NOT NULL,
    is_stockout_suspected INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (dataset_id, product_id, date)
);

CREATE TABLE IF NOT EXISTS forecasts (
    dataset_id INTEGER NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    product_id TEXT NOT NULL,
    horizon_days INTEGER NOT NULL,
    winning_model TEXT NOT NULL,
    confidence TEXT NOT NULL CHECK (confidence IN ('high', 'medium', 'low', 'none')),
    forecast_allowed INTEGER NOT NULL,
    insufficient_reason TEXT,
    history_days INTEGER NOT NULL,
    daily_demand REAL,
    daily_error REAL,
    total_forecast REAL,
    p10_total REAL,
    p90_total REAL,
    backtest_wape REAL,
    baseline_wape REAL,
    model_scores_json TEXT,
    daily_forecast_json TEXT,
    computed_at TEXT NOT NULL,
    PRIMARY KEY (dataset_id, product_id, horizon_days)
);

CREATE TABLE IF NOT EXISTS anomalies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    dataset_id INTEGER NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    product_id TEXT NOT NULL,
    date TEXT NOT NULL,
    anomaly_type TEXT NOT NULL,
    robust_z REAL,
    pct_change REAL,
    details_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS product_decisions (
    dataset_id INTEGER NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    product_id TEXT NOT NULL,
    status TEXT NOT NULL,
    days_of_cover REAL,
    reorder_point REAL,
    raw_order_qty REAL,
    recommended_order_qty INTEGER NOT NULL DEFAULT 0,
    order_cost REAL NOT NULL DEFAULT 0.0,
    order_by_date TEXT,
    margin_per_unit REAL NOT NULL DEFAULT 0.0,
    margin_at_risk REAL NOT NULL DEFAULT 0.0,
    cash_tied_up REAL NOT NULL DEFAULT 0.0,
    days_since_last_sale INTEGER,
    stock_advice_disabled INTEGER NOT NULL DEFAULT 0,
    facts_json TEXT NOT NULL,
    explanation_text TEXT NOT NULL,
    explanation_source TEXT NOT NULL DEFAULT 'template',
    PRIMARY KEY (dataset_id, product_id)
);

CREATE TABLE IF NOT EXISTS dues (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    dataset_id INTEGER NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    party_name TEXT NOT NULL,
    direction TEXT NOT NULL CHECK (direction IN ('to_collect', 'to_pay')),
    amount REAL NOT NULL,
    due_date TEXT NOT NULL,
    is_settled INTEGER NOT NULL DEFAULT 0,
    notes TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    dataset_id INTEGER NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    severity TEXT NOT NULL,
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    is_read INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    dataset_id INTEGER NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    start_date TEXT NOT NULL,
    end_date TEXT NOT NULL,
    uplift_pct REAL NOT NULL,
    source TEXT NOT NULL CHECK (source IN ('historical', 'owner_estimate'))
);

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
);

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
);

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
);

CREATE INDEX IF NOT EXISTS idx_sales_raw_dataset_prod_date
    ON sales_raw(dataset_id, product_id, date);
CREATE INDEX IF NOT EXISTS idx_sales_daily_dataset_prod
    ON sales_daily(dataset_id, product_id, date);
CREATE INDEX IF NOT EXISTS idx_row_issues_batch
    ON upload_row_issues(batch_id, disposition);
CREATE INDEX IF NOT EXISTS idx_decisions_dataset_status
    ON product_decisions(dataset_id, status);
CREATE INDEX IF NOT EXISTS idx_wa_messages_dispatch
    ON whatsapp_messages(dispatch_id, created_at);
CREATE INDEX IF NOT EXISTS idx_wa_messages_wamid
    ON whatsapp_messages(wa_message_id);
