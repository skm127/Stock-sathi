"""Pydantic response and request schemas aligned with frontend TypeScript contracts."""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel


FileType = Literal["sales", "inventory", "products"]
DispositionType = Literal["accepted", "flagged", "rejected"]
ConfidenceType = Literal["high", "medium", "low", "none"]


class InspectFileResult(BaseModel):
    file_type: FileType
    filename: str
    headers: List[str]
    required_columns: List[str]
    optional_columns: List[str]
    suggested_mapping: Dict[str, Optional[str]]
    missing_required: List[str]
    sample_rows: List[Dict[str, str]]
    row_preview_count: int
    is_empty: bool


class InspectUploadResponse(BaseModel):
    files: List[InspectFileResult]


class FileQualitySummary(BaseModel):
    batch_id: int
    file_type: FileType
    filename: str
    status: Literal["loaded", "blocked"]
    block_reason: Optional[str] = None
    rows_read: int
    accepted_count: int
    flagged_count: int
    rejected_count: int
    raw_sales_value: float
    loaded_sales_value: float
    rejected_sales_value: float
    qty_times_price_value: float
    column_mapping: Dict[str, str]


class RowIssueItem(BaseModel):
    id: int
    batch_id: int
    file_type: FileType
    row_number: int
    disposition: DispositionType
    issue_codes: List[str]
    reason: str
    raw_row: Dict[str, Any]


class QualityReportResponse(BaseModel):
    dataset_id: Optional[int] = None
    dataset_name: Optional[str] = None
    health_score: float
    has_sales: bool
    has_inventory: bool
    has_products: bool
    last_sales_date: Optional[str] = None
    files: List[FileQualitySummary]
    issues: List[RowIssueItem]
    unknown_products: List[str]


class ActionItemSchema(BaseModel):
    product_id: str
    product_name: str
    category: str
    status: str
    confidence: ConfidenceType
    forecast_allowed: bool
    insufficient_reason: Optional[str] = None
    winning_model: str
    history_days: int
    current_stock: Optional[float] = None
    on_order_qty: int
    pack_size: int
    shelf_life_days: Optional[int] = None
    expiry_date: Optional[str] = None
    days_to_expiry: Optional[int] = None
    lead_time_days: int
    lead_time_assumed: bool
    days_of_cover: Optional[float] = None
    daily_demand: Optional[float] = None
    daily_error: Optional[float] = None
    reorder_point: Optional[float] = None
    file_reorder_level: float
    raw_order_qty: Optional[float] = None
    recommended_order_qty: int
    order_cost: float
    order_by_date: Optional[str] = None
    selling_price: float
    unit_cost: float
    margin_per_unit: float
    margin_at_risk: float
    cash_tied_up: float
    days_since_last_sale: Optional[int] = None
    stock_advice_disabled: bool
    is_unknown_placeholder: bool
    has_anomaly: bool
    has_stockout_flag: bool
    explanation_text: str
    explanation_source: Literal["llm", "template"] = "template"


class KpiSummary(BaseModel):
    margin_at_risk: float
    cash_in_slow_dead: float
    recommended_order_spend: float
    critical_count: int
    reorder_count: int
    slow_dead_count: int
    insufficient_data_count: int
    total_products: int


class ActionsResponse(BaseModel):
    dataset_id: int
    dataset_name: str
    last_sales_date: Optional[str] = None
    stock_advice_disabled: bool
    kpis: KpiSummary
    items: List[ActionItemSchema]


class ProductSeriesPoint(BaseModel):
    date: str
    actual: Optional[float] = None
    forecast: Optional[float] = None
    p10: Optional[float] = None
    p90: Optional[float] = None
    is_anomaly: bool = False
    anomaly_type: Optional[str] = None


class AnomalyRecordSchema(BaseModel):
    date: str
    anomaly_type: str
    robust_z: Optional[float] = None
    pct_change: Optional[float] = None
    details: Dict[str, Any] = {}


class SkuWeekdayPoint(BaseModel):
    day: str
    avg_units: float
    vs_avg_pct: float


class ProductDetailResponse(BaseModel):
    item: ActionItemSchema
    horizon_days: int
    total_forecast: Optional[float] = None
    p10_total: Optional[float] = None
    p90_total: Optional[float] = None
    backtest_wape: Optional[float] = None
    baseline_wape: Optional[float] = None
    model_scores: Dict[str, float]
    anomalies: List[AnomalyRecordSchema]
    series: List[ProductSeriesPoint]
    weekday_pattern: List[SkuWeekdayPoint] = []
    facts: Dict[str, Any]


class HorizonForecastItem(BaseModel):
    product_id: str
    product_name: str
    category: str
    winning_model: str
    confidence: ConfidenceType
    forecast_allowed: bool
    insufficient_reason: Optional[str] = None
    history_days: int
    daily_demand: Optional[float] = None
    daily_error: Optional[float] = None
    total_forecast: Optional[float] = None
    p10_total: Optional[float] = None
    p90_total: Optional[float] = None


class ForecastHorizonResponse(BaseModel):
    dataset_id: int
    horizon_days: int
    items: List[HorizonForecastItem]


class PlanRequest(BaseModel):
    budget: float
    subtract_dues: bool = False
    demand_uplift_pct: float = 0.0
    extra_lead_days: int = 0


class ShockAppliedSchema(BaseModel):
    demand_uplift_pct: float
    extra_lead_days: int


class PlanLineItemSchema(BaseModel):
    product_id: str
    product_name: str
    category: str
    status: str
    recommended_order_qty: int
    pack_size: int
    packs_ordered: int
    unit_cost: float
    total_cost: float
    margin_protected: float
    margin_per_rupee: float
    order_by_date: Optional[str] = None
    explanation_text: str


class PlanResponse(BaseModel):
    budget: float
    dues_deducted: float
    effective_budget: float
    spent: float
    remaining_budget: float
    total_margin_protected: float
    sales_at_risk_waiting: float
    shock_applied: Optional[ShockAppliedSchema] = None
    buy_now: List[PlanLineItemSchema]
    can_wait: List[PlanLineItemSchema]


class ReplayRequest(BaseModel):
    cutoff_date: str
    days: int = 30


class ReplayRuleSummary(BaseModel):
    stockout_days: int
    lost_sales_inr: float
    avg_inventory_value_inr: float


class ReplayProductRow(BaseModel):
    product_id: str
    product_name: str
    old_lost_sales_inr: float
    stocksaathi_lost_sales_inr: float
    old_stockout_days: int
    stocksaathi_stockout_days: int
    winner: Literal["stocksaathi", "old_rule", "tie"]


class ReplayResponse(BaseModel):
    cutoff_date: str
    replay_days: int
    is_simulation: Literal[True] = True
    simulation_label: str
    old_rule: ReplayRuleSummary
    stocksaathi: ReplayRuleSummary
    per_product: List[ReplayProductRow]


class SalesReconciliationSchema(BaseModel):
    raw_file_sales_value: float
    loaded_sales_value: float
    rejected_sales_value: float
    qty_times_price_value: float
    difference_explained: str


class CoverageSummarySchema(BaseModel):
    total_products: int
    products_with_status: int
    products_with_forecast: int
    products_declined_to_guess: int


class PerProductAccuracySchema(BaseModel):
    product_id: str
    product_name: str
    winning_model: str
    model_wape: Optional[float] = None
    baseline_wape: Optional[float] = None
    beat_baseline: Optional[bool] = None


class AccuracySummarySchema(BaseModel):
    overall_model_wape: Optional[float] = None
    overall_baseline_wape: Optional[float] = None
    per_product: List[PerProductAccuracySchema]


class ExpectedFindingMissSchema(BaseModel):
    target_id: str
    check: str
    expected: str
    actual: str


class ExpectedFindingsComparisonSchema(BaseModel):
    available: bool
    matched: int
    total: int
    misses: List[ExpectedFindingMissSchema]


class TestReportResponse(BaseModel):
    dataset_id: int
    dataset_name: str
    row_accounting_passed: bool
    files: List[FileQualitySummary]
    sales_value_reconciliation: SalesReconciliationSchema
    coverage: CoverageSummarySchema
    accuracy: AccuracySummarySchema
    expected_findings_comparison: ExpectedFindingsComparisonSchema


class MoneyLeakResponse(BaseModel):
    dataset_id: int
    margin_at_risk: float
    cash_stuck_in_slow: float
    estimated_missed_sales: float
    stockout_sku_count: int
    is_estimate: Literal[True] = True
    label: str


class SalesPeriodPoint(BaseModel):
    period: str
    revenue: float
    units: float


class TrendProductItem(BaseModel):
    product_id: str
    product_name: str
    category: str
    pct_change: float


class WeekdayPatternPoint(BaseModel):
    day: str
    avg_revenue: float
    avg_units: float
    vs_avg_pct: float


class UnusualChangeItem(BaseModel):
    product_id: str
    product_name: str
    date: str
    anomaly_type: str
    message: str


class SalesSummaryResponse(BaseModel):
    dataset_id: int
    this_week_rev: float
    wow_pct: float
    this_month_rev: float
    mom_pct: float
    weekly: List[SalesPeriodPoint]
    monthly: List[SalesPeriodPoint]
    weekday_pattern: List[WeekdayPatternPoint] = []
    rising_products: List[TrendProductItem]
    falling_products: List[TrendProductItem]
    unusual_changes: List[UnusualChangeItem] = []
    summary_text: str
    summary_source: str


class EventCreateRequest(BaseModel):
    name: str
    start_date: str
    end_date: str
    uplift_pct: float = 25.0


class EventSchema(BaseModel):
    id: int
    dataset_id: int
    name: str
    start_date: str
    end_date: str
    uplift_pct: float
    source: Literal["historical", "owner_estimate"]


class StockUpsertRequest(BaseModel):
    product_id: str
    product_name: str
    category: str
    pack_size: int = 1
    current_stock: float = 0.0
    reorder_level: float = 0.0
    unit_cost: float = 0.0
    lead_time_days: int = 7
    on_order_qty: int = 0
    mrp: Optional[float] = None
    expiry_date: Optional[str] = None
    launch_date: Optional[str] = None


class StockPatchRequest(BaseModel):
    product_name: Optional[str] = None
    category: Optional[str] = None
    pack_size: Optional[int] = None
    current_stock: Optional[float] = None
    add_received_qty: Optional[float] = None
    reorder_level: Optional[float] = None
    unit_cost: Optional[float] = None
    mrp: Optional[float] = None
    expiry_date: Optional[str] = None
    lead_time_days: Optional[int] = None
    on_order_qty: Optional[int] = None


class ShortageReportRequest(BaseModel):
    note: str = ""


class DueCreateRequest(BaseModel):
    party_name: str
    direction: Literal["to_collect", "to_pay"]
    amount: float
    due_date: str
    notes: str = ""


class DuePatchRequest(BaseModel):
    is_settled: bool


class DueSchema(BaseModel):
    id: int
    dataset_id: int
    party_name: str
    direction: Literal["to_collect", "to_pay"]
    amount: float
    due_date: str
    is_settled: bool
    notes: str


class LoginRequest(BaseModel):
    role: Literal["owner", "employee"]
    pin: str = ""
    owner_name: str = ""
    shop_name: str = ""
    state: str = ""
    warehouse_phone: str = ""
    owner_whatsapp_phone: Optional[str] = None
    whatsapp_opt_in: Optional[bool] = None
    bot_language: Optional[Literal["en", "hi", "or"]] = None
    password: str = ""
    verify_existing: bool = False


class LoginResponse(BaseModel):
    role: Literal["owner", "employee"]
    display_name: str
    permissions: List[str]
    owner_name: str = "Shop Owner"
    shop_name: str = "StockSaathi Kirana Store"
    state: str = "Odisha"
    warehouse_phone: str = ""
    owner_whatsapp_phone: str = ""
    whatsapp_opt_in: bool = False
    bot_language: str = "en"
    has_password: bool = False
    is_configured: bool = False
    supported_states: List[str] = []


class ShopProfileResponse(BaseModel):
    owner_name: str
    shop_name: str
    state: str
    warehouse_phone: str
    owner_whatsapp_phone: str = ""
    whatsapp_opt_in: bool = False
    bot_language: str = "en"
    active_role: str
    has_password: bool
    is_configured: bool
    supported_states: List[str]


class NotificationSchema(BaseModel):
    id: int
    dataset_id: int
    severity: str
    title: str
    body: str
    payload: Dict[str, Any]
    created_at: str
    is_read: bool


class AgentRunResponse(BaseModel):
    alerts_created: int
    notifications: List[NotificationSchema]


class FestiveStockNeededSchema(BaseModel):
    product_id: str
    product_name: str
    category: str
    current_stock: Optional[float] = None
    expected_fest_units: float
    extra_units_to_order: int
    extra_boxes_to_order: int
    pack_size: int
    order_by_date: str
    estimated_cost: float
    uplift_pct: float
    source: str


class FestiveTimelineEventSchema(BaseModel):
    id: str
    name: str
    kind: str
    date_label: str = ""
    start_date: str
    end_date: str
    days_until: int
    is_active_now: bool
    prep_window_days: int
    order_by_date: str
    uplift_pct: float
    uplift_source: str
    prep_note: str
    total_extra_units: int
    total_extra_boxes: int
    total_extra_cost: float
    stocks_needed: List[FestiveStockNeededSchema]


class FestiveTimelineResponse(BaseModel):
    dataset_id: int
    state: str = "Odisha"
    reference_date: str
    planning_disclaimer: str = ""
    events: List[FestiveTimelineEventSchema]


class WarehouseDispatchItemSchema(BaseModel):
    product_id: str
    product_name: str
    category: str
    pack_size: int
    boxes_needed: int
    units_needed: int
    requested_delivery_date: str
    estimated_cost: float
    reason_tag: str
    priority: int


class WarehouseDispatchResponse(BaseModel):
    dataset_id: int
    shop_name: str
    owner_name: str
    state: str
    warehouse_phone: str
    earliest_delivery_date: str
    total_items: int
    total_boxes: int
    total_cost: float
    paused_expiring_items: List[str] = []
    message_text: str
    wa_me_url: str
    auto_sent: bool = False
    last_approved_at: Optional[str] = None
    items: List[WarehouseDispatchItemSchema]
    recent_dispatches: List[Dict[str, Any]]


class MarketCommoditySchema(BaseModel):
    id: str
    label: str
    avg_retail_price_per_kg: Optional[float] = None
    unit_label: str
    yoy_change_pct: float
    trend: str
    keywords: List[str] = []


class PriceWatchItemSchema(BaseModel):
    product_id: str
    product_name: str
    category: str
    pack_size: int
    shelf_life_days: Optional[int] = None
    unit_cost: float
    prev_unit_cost: Optional[float] = None
    cost_change_pct: float
    selling_price: float
    mrp: Optional[float] = None
    suggested_selling_price: Optional[float] = None
    current_margin_rs: float
    current_margin_pct: float
    guard_status: str
    guard_note: str
    matched_commodity: Optional[str] = None
    market_avg_price: Optional[float] = None
    market_yoy_pct: Optional[float] = None
    market_trend: Optional[str] = None
    buy_signal: str
    buy_hint: str
    is_expiry_risk: bool


class ExpiryAlertSchema(BaseModel):
    product_id: str
    product_name: str
    category: str
    current_stock: Optional[float] = None
    days_of_cover: float
    shelf_life_days: Optional[int] = None
    expiry_date: Optional[str] = None
    days_to_expiry: Optional[int] = None
    at_risk_units: int = 0
    at_risk_cost: float = 0.0
    rescue_price: float = 0.0
    severity: str
    action_hint: str


class PriceWatchResponse(BaseModel):
    dataset_id: int
    as_of_date: str
    source: str
    headline: str
    disclaimers: List[str]
    macro: Dict[str, Any]
    commodities: List[MarketCommoditySchema]
    summary: Dict[str, int]
    items: List[PriceWatchItemSchema]
    expiry_alerts: List[ExpiryAlertSchema]
    recent_cost_updates: List[Dict[str, Any]]


class SyncStatusResponse(BaseModel):
    dataset_id: Optional[int] = None
    dataset_name: Optional[str] = None
    auto_sync_at: Optional[str] = None
    shop_name: str = "StockSaathi Kirana Store"
    owner_name: str = "Shop Owner"
    state: str = "Odisha"
    unread_notifications: int = 0
    critical_count: int = 0
    price_alert_count: int = 0
    expiry_alert_count: int = 0
    next_festival_name: Optional[str] = None
    next_festival_order_by: Optional[str] = None


class WhatsAppSendRequest(BaseModel):
    dispatch_id: Optional[int] = None
    budget_cap: Optional[float] = None


class WhatsAppSandboxInboundRequest(BaseModel):
    sender_phone: str
    text_body: str = ""
    button_id: Optional[str] = None
    peer_hint: Optional[Literal["owner", "supplier"]] = None


class WhatsAppMessageSchema(BaseModel):
    id: int
    dataset_id: Optional[int] = None
    dispatch_id: Optional[int] = None
    direction: str
    peer_role: str
    phone: str
    wa_message_id: Optional[str] = None
    message_type: str
    body_text: str
    delivery_status: str
    created_at: str


class WhatsAppDispatchRecordSchema(BaseModel):
    id: int
    dataset_id: int
    shop_name: str
    owner_name: str
    state: str
    warehouse_phone: str
    message_text: str
    total_boxes: int
    total_cost: float
    status: str
    bot_status: str = "draft"
    wa_message_id: Optional[str] = None
    supplier_eta_date: Optional[str] = None
    approval_channel: str = "web_ui"
    supplier_notes: str = ""
    sent_at: Optional[str] = None
    supplier_confirmed_at: Optional[str] = None
    delivered_at: Optional[str] = None
    created_at: str
    approved_at: str
    items: List[WarehouseDispatchItemSchema] = []


class WhatsAppBotStatusResponse(BaseModel):
    provider: str
    meta_configured: bool
    owner_whatsapp_phone: str
    warehouse_phone: str
    whatsapp_opt_in: bool
    bot_language: str
    auto_sent: bool = False
    dispatches: List[WhatsAppDispatchRecordSchema]
    messages: List[WhatsAppMessageSchema]





