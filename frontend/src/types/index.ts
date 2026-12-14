export type UserRole = "owner" | "employee";

export type ProductStatus =
  | "Critical"
  | "Reorder"
  | "Healthy"
  | "Slow"
  | "Dead"
  | "Insufficient Data"
  | "Forecast Only"
  | "Needs Stock Count";

export type ConfidenceTier = "high" | "medium" | "low" | "none";
export type FileType = "sales" | "inventory" | "products";

export interface InspectFileResult {
  file_type: FileType;
  filename: string;
  headers: string[];
  required_columns: string[];
  optional_columns: string[];
  suggested_mapping: Record<string, string | null>;
  missing_required: string[];
  sample_rows: Record<string, string>[];
  row_preview_count: number;
  is_empty: boolean;
}

export interface FileQualitySummary {
  batch_id: number;
  file_type: FileType;
  filename: string;
  status: "loaded" | "blocked";
  block_reason: string | null;
  rows_read: number;
  accepted_count: number;
  flagged_count: number;
  rejected_count: number;
  raw_sales_value: number;
  loaded_sales_value: number;
  rejected_sales_value: number;
  qty_times_price_value: number;
  column_mapping: Record<string, string>;
}

export interface RowIssueItem {
  id: number;
  batch_id: number;
  file_type: FileType;
  row_number: number;
  disposition: "accepted" | "flagged" | "rejected";
  issue_codes: string[];
  reason: string;
  raw_row: Record<string, unknown>;
}

export interface QualityReport {
  dataset_id: number | null;
  dataset_name: string | null;
  health_score: number;
  has_sales: boolean;
  has_inventory: boolean;
  has_products: boolean;
  last_sales_date: string | null;
  files: FileQualitySummary[];
  issues: RowIssueItem[];
  unknown_products: string[];
}

export interface ActionItem {
  product_id: string;
  product_name: string;
  category: string;
  status: ProductStatus;
  confidence: ConfidenceTier;
  forecast_allowed: boolean;
  insufficient_reason: string | null;
  winning_model: string;
  history_days: number;
  current_stock: number | null;
  on_order_qty: number;
  pack_size: number;
  shelf_life_days?: number | null;
  expiry_date?: string | null;
  days_to_expiry?: number | null;
  lead_time_days: number;
  lead_time_assumed: boolean;
  days_of_cover: number | null;
  daily_demand: number | null;
  daily_error: number | null;
  reorder_point: number | null;
  file_reorder_level: number;
  raw_order_qty: number | null;
  recommended_order_qty: number;
  order_cost: number;
  order_by_date: string | null;
  selling_price: number;
  unit_cost: number;
  margin_per_unit: number;
  margin_at_risk: number;
  cash_tied_up: number;
  days_since_last_sale: number | null;
  stock_advice_disabled: boolean;
  is_unknown_placeholder: boolean;
  has_anomaly: boolean;
  has_stockout_flag: boolean;
  explanation_text: string;
  explanation_source: "llm" | "template";
}

export interface ActionsResponse {
  dataset_id: number;
  dataset_name: string;
  last_sales_date: string | null;
  stock_advice_disabled: boolean;
  kpis: {
    margin_at_risk: number;
    cash_in_slow_dead: number;
    recommended_order_spend: number;
    critical_count: number;
    reorder_count: number;
    slow_dead_count: number;
    insufficient_data_count: number;
    total_products: number;
  };
  items: ActionItem[];
}

export interface ProductSeriesPoint {
  date: string;
  actual: number | null;
  forecast: number | null;
  p10: number | null;
  p90: number | null;
  is_anomaly?: boolean;
  anomaly_type?: string | null;
}

export interface ProductDetailResponse {
  item: ActionItem;
  horizon_days: number;
  total_forecast: number | null;
  p10_total: number | null;
  p90_total: number | null;
  backtest_wape: number | null;
  baseline_wape: number | null;
  model_scores: Record<string, number>;
  anomalies: {
    date: string;
    anomaly_type: string;
    robust_z: number | null;
    pct_change: number | null;
    details: Record<string, unknown>;
  }[];
  series: ProductSeriesPoint[];
  weekday_pattern?: { day: string; avg_units: number; vs_avg_pct: number }[];
  facts: Record<string, unknown>;
}

export interface PlanLineItem {
  product_id: string;
  product_name: string;
  category: string;
  status: ProductStatus;
  recommended_order_qty: number;
  pack_size: number;
  packs_ordered: number;
  unit_cost: number;
  total_cost: number;
  margin_protected: number;
  margin_per_rupee: number;
  order_by_date: string | null;
  explanation_text: string;
}

export interface PlanResponse {
  budget: number;
  dues_deducted: number;
  effective_budget: number;
  spent: number;
  remaining_budget: number;
  total_margin_protected: number;
  sales_at_risk_waiting: number;
  shock_applied: {
    demand_uplift_pct: number;
    extra_lead_days: number;
  } | null;
  buy_now: PlanLineItem[];
  can_wait: PlanLineItem[];
}

export interface ReplayResponse {
  cutoff_date: string;
  replay_days: number;
  is_simulation: true;
  simulation_label: string;
  old_rule: {
    stockout_days: number;
    lost_sales_inr: number;
    avg_inventory_value_inr: number;
  };
  stocksaathi: {
    stockout_days: number;
    lost_sales_inr: number;
    avg_inventory_value_inr: number;
  };
  per_product: {
    product_id: string;
    product_name: string;
    old_lost_sales_inr: number;
    stocksaathi_lost_sales_inr: number;
    old_stockout_days: number;
    stocksaathi_stockout_days: number;
    winner: "stocksaathi" | "old_rule" | "tie";
  }[];
}

export interface TestReportResponse {
  dataset_id: number;
  dataset_name: string;
  row_accounting_passed: boolean;
  files: FileQualitySummary[];
  sales_value_reconciliation: {
    raw_file_sales_value: number;
    loaded_sales_value: number;
    rejected_sales_value: number;
    qty_times_price_value: number;
    difference_explained: string;
  };
  coverage: {
    total_products: number;
    products_with_status: number;
    products_with_forecast: number;
    products_declined_to_guess: number;
  };
  accuracy: {
    overall_model_wape: number | null;
    overall_baseline_wape: number | null;
    per_product: {
      product_id: string;
      product_name: string;
      winning_model: string;
      model_wape: number | null;
      baseline_wape: number | null;
      beat_baseline: boolean | null;
    }[];
  };
  expected_findings_comparison: {
    available: boolean;
    matched: number;
    total: number;
    misses: { target_id: string; check: string; expected: string; actual: string }[];
  };
}

export interface MoneyLeakResponse {
  dataset_id: number;
  margin_at_risk: number;
  cash_stuck_in_slow: number;
  estimated_missed_sales: number;
  stockout_sku_count: number;
  is_estimate: true;
  label: string;
}

export interface SalesSummaryResponse {
  dataset_id: number;
  this_week_rev: number;
  wow_pct: number;
  this_month_rev: number;
  mom_pct: number;
  weekly: { period: string; revenue: number; units: number }[];
  monthly: { period: string; revenue: number; units: number }[];
  weekday_pattern: { day: string; avg_revenue: number; avg_units: number; vs_avg_pct: number }[];
  rising_products: { product_id: string; product_name: string; category: string; pct_change: number }[];
  falling_products: { product_id: string; product_name: string; category: string; pct_change: number }[];
  unusual_changes: { product_id: string; product_name: string; date: string; anomaly_type: string; message: string }[];
  summary_text: string;
  summary_source: string;
}

export interface FestiveStockNeeded {
  product_id: string;
  product_name: string;
  category: string;
  current_stock: number | null;
  expected_fest_units: number;
  extra_units_to_order: number;
  extra_boxes_to_order: number;
  pack_size: number;
  order_by_date: string;
  estimated_cost: number;
  uplift_pct: number;
  source: string;
}

export interface FestiveTimelineEvent {
  id: string;
  name: string;
  kind: string;
  date_label: string;
  start_date: string;
  end_date: string;
  days_until: number;
  is_active_now: boolean;
  prep_window_days: number;
  order_by_date: string;
  uplift_pct: number;
  uplift_source: string;
  prep_note: string;
  total_extra_units: number;
  total_extra_boxes: number;
  total_extra_cost: number;
  stocks_needed: FestiveStockNeeded[];
}

export interface FestiveTimelineResponse {
  dataset_id: number;
  state: string;
  reference_date: string;
  planning_disclaimer: string;
  events: FestiveTimelineEvent[];
}

export interface MarketCommodity {
  id: string;
  label: string;
  avg_retail_price_per_kg: number | null;
  unit_label: string;
  yoy_change_pct: number;
  trend: string;
}

export interface PriceWatchItem {
  product_id: string;
  product_name: string;
  category: string;
  pack_size: number;
  shelf_life_days: number | null;
  unit_cost: number;
  prev_unit_cost: number | null;
  cost_change_pct: number;
  selling_price: number;
  mrp: number | null;
  suggested_selling_price: number | null;
  current_margin_rs: number;
  current_margin_pct: number;
  guard_status: string;
  guard_note: string;
  matched_commodity: string | null;
  market_avg_price: number | null;
  market_yoy_pct: number | null;
  market_trend: string | null;
  buy_signal: string;
  buy_hint: string;
  is_expiry_risk: boolean;
}

export interface ExpiryAlert {
  product_id: string;
  product_name: string;
  category: string;
  current_stock: number | null;
  days_of_cover: number;
  shelf_life_days: number | null;
  expiry_date: string | null;
  days_to_expiry: number | null;
  at_risk_units: number;
  at_risk_cost: number;
  rescue_price: number;
  severity: string;
  action_hint: string;
}

export interface PriceWatchResponse {
  dataset_id: number;
  as_of_date: string;
  source: string;
  headline: string;
  disclaimers: string[];
  macro: { retail_cpi_yoy_pct: number; food_cpi_yoy_pct: number };
  commodities: MarketCommodity[];
  summary: {
    cost_spikes_count: number;
    margin_squeezed_count: number;
    buy_early_count: number;
    small_lots_count: number;
    expiry_risk_count: number;
  };
  items: PriceWatchItem[];
  expiry_alerts: ExpiryAlert[];
  recent_cost_updates: {
    product_id: string;
    old_cost: number | null;
    new_cost: number;
    mrp: number | null;
    recorded_at: string;
    source: string;
  }[];
}

export interface ShopProfile {
  owner_name: string;
  shop_name: string;
  state: string;
  warehouse_phone: string;
  owner_whatsapp_phone: string;
  whatsapp_opt_in: boolean;
  bot_language: "en" | "hi" | "or";
  active_role: UserRole;
  has_password: boolean;
  is_configured: boolean;
  supported_states: string[];
}

export interface WarehouseDispatchItem {
  product_id: string;
  product_name: string;
  category: string;
  pack_size: number;
  boxes_needed: number;
  units_needed: number;
  requested_delivery_date: string;
  estimated_cost: number;
  reason_tag: string;
  priority: number;
}

export interface WarehouseDispatchResponse {
  dataset_id: number;
  shop_name: string;
  owner_name: string;
  state: string;
  warehouse_phone: string;
  earliest_delivery_date: string;
  total_items: number;
  total_boxes: number;
  total_cost: number;
  paused_expiring_items?: string[];
  message_text: string;
  wa_me_url: string;
  auto_sent: boolean;
  last_approved_at: string | null;
  items: WarehouseDispatchItem[];
  recent_dispatches: {
    id: number;
    shop_name: string;
    state: string;
    total_boxes: number;
    total_cost: number;
    status: string;
    approved_at: string;
  }[];
}

export interface SyncStatusResponse {
  dataset_id: number | null;
  dataset_name: string | null;
  auto_sync_at: string | null;
  shop_name: string;
  owner_name: string;
  state: string;
  unread_notifications: number;
  critical_count: number;
  price_alert_count: number;
  expiry_alert_count: number;
  next_festival_name: string | null;
  next_festival_order_by: string | null;
}

export interface EventItem {
  id: number;
  dataset_id: number;
  name: string;
  start_date: string;
  end_date: string;
  uplift_pct: number;
  source: "historical" | "owner_estimate";
}

export interface DueItem {
  id: number;
  dataset_id: number;
  party_name: string;
  direction: "to_collect" | "to_pay";
  amount: number;
  due_date: string;
  is_settled: boolean;
  notes: string;
}

export interface WhatsAppMessageItem {
  id: number;
  dataset_id: number | null;
  dispatch_id: number | null;
  direction: "outbound" | "inbound";
  peer_role: "owner" | "supplier" | "unknown";
  phone: string;
  wa_message_id: string | null;
  message_type: string;
  body_text: string;
  delivery_status: string;
  created_at: string;
}

export interface WhatsAppDispatchRecord {
  id: number;
  dataset_id: number;
  shop_name: string;
  owner_name: string;
  state: string;
  warehouse_phone: string;
  message_text: string;
  total_boxes: number;
  total_cost: number;
  status: string;
  bot_status: string;
  wa_message_id: string | null;
  supplier_eta_date: string | null;
  approval_channel: string;
  supplier_notes: string;
  sent_at: string | null;
  supplier_confirmed_at: string | null;
  delivered_at: string | null;
  created_at: string;
  approved_at: string;
  items: WarehouseDispatchItem[];
}

export interface WhatsAppBotStatus {
  provider: string;
  meta_configured: boolean;
  owner_whatsapp_phone: string;
  warehouse_phone: string;
  whatsapp_opt_in: boolean;
  bot_language: "en" | "hi" | "or";
  auto_sent: boolean;
  dispatches: WhatsAppDispatchRecord[];
  messages: WhatsAppMessageItem[];
}

export interface NotificationItem {
  id: number;
  dataset_id: number;
  severity: string;
  title: string;
  body: string;
  payload: Record<string, unknown>;
  created_at: string;
  is_read: boolean;
}

