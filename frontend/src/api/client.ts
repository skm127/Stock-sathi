import type {
  ActionsResponse,
  DueItem,
  EventItem,
  FestiveTimelineResponse,
  FileType,
  InspectFileResult,
  MoneyLeakResponse,
  NotificationItem,
  PlanResponse,
  PriceWatchResponse,
  ProductDetailResponse,
  QualityReport,
  ReplayResponse,
  SalesSummaryResponse,
  ShopProfile,
  SyncStatusResponse,
  TestReportResponse,
  UserRole,
  WarehouseDispatchResponse,
  WhatsAppBotStatus,
} from "@/types";

const API_BASE = (import.meta.env?.VITE_API_BASE_URL as string | undefined) || "/api";

export function notifyStoreUpdated(): void {
  if (typeof window !== "undefined") {
    window.dispatchEvent(new CustomEvent("stocksaathi:updated"));
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const isLocalHost =
    typeof window !== "undefined" &&
    (window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1");
  const offlineMsg = isLocalHost
    ? "Cannot connect to StockSaathi backend on http://127.0.0.1:8000. Start uvicorn in backend/ and try again."
    : `Cannot reach StockSaathi API (${API_BASE}). Verify the backend service is deployed and running.`;
  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}`, init);
  } catch {
    throw new Error(offlineMsg);
  }
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      detail = data.detail || data.message || detail;
    } catch {
      const text = await res.text();
      if (res.status >= 500 && (!text || text.includes("ECONNREFUSED"))) {
        detail = offlineMsg;
      } else if (text) {
        detail = text;
      }
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export const api = {
  inspectUpload(files: Partial<Record<FileType, File>>) {
    const fd = new FormData();
    if (files.sales) fd.append("sales", files.sales);
    if (files.inventory) fd.append("inventory", files.inventory);
    if (files.products) fd.append("products", files.products);
    return request<{ files: InspectFileResult[] }>("/upload/inspect", {
      method: "POST",
      body: fd,
    });
  },

  async uploadFiles(
    files: Partial<Record<FileType, File>>,
    columnMappings: Partial<Record<FileType, Record<string, string | null>>>,
    datasetName?: string
  ) {
    const fd = new FormData();
    if (files.sales) fd.append("sales", files.sales);
    if (files.inventory) fd.append("inventory", files.inventory);
    if (files.products) fd.append("products", files.products);
    fd.append("column_mappings", JSON.stringify(columnMappings));
    if (datasetName) fd.append("dataset_name", datasetName);
    const out = await request<QualityReport>("/upload", {
      method: "POST",
      body: fd,
    });
    notifyStoreUpdated();
    return out;
  },

  async loadSampleDataset() {
    const out = await request<QualityReport>("/upload/sample", { method: "POST" });
    notifyStoreUpdated();
    return out;
  },

  getQuality() {
    return request<QualityReport>("/quality");
  },

  getActions(params?: { status?: string; search?: string; lang?: "en" | "hi" | "or"; role?: UserRole }) {
    const qs = new URLSearchParams();
    if (params?.status) qs.set("status", params.status);
    if (params?.search) qs.set("search", params.search);
    if (params?.lang) qs.set("lang", params.lang);
    if (params?.role) qs.set("role", params.role);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request<ActionsResponse>(`/actions${suffix}`);
  },

  getProductDetail(productId: string, days = 30, lang: "en" | "hi" | "or" = "en") {
    return request<ProductDetailResponse>(
      `/products/${encodeURIComponent(productId)}?days=${days}&lang=${lang}`
    );
  },

  runPlan(payload: {
    budget: number;
    subtract_dues?: boolean;
    demand_uplift_pct?: number;
    extra_lead_days?: number;
  }) {
    return request<PlanResponse>("/plan", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },

  runReplay(payload: { cutoff_date: string; days?: number }) {
    return request<ReplayResponse>("/replay", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },

  getTestReport() {
    return request<TestReportResponse>("/test-report");
  },

  getMoneyLeak() {
    return request<MoneyLeakResponse>("/money-leak");
  },

  getSalesSummary(lang: "en" | "hi" | "or" = "en") {
    return request<SalesSummaryResponse>(`/sales-summary?lang=${lang}`);
  },

  getFestiveTimeline() {
    return request<FestiveTimelineResponse>("/festive-timeline");
  },

  getPriceWatch() {
    return request<PriceWatchResponse>("/price-watch");
  },

  getSyncStatus() {
    return request<SyncStatusResponse>("/sync-status");
  },

  getProfile() {
    return request<ShopProfile>("/profile");
  },

  getWarehouseDispatch() {
    return request<WarehouseDispatchResponse>("/warehouse-dispatch");
  },

  async approveWarehouseDispatch() {
    const out = await request<WarehouseDispatchResponse>("/warehouse-dispatch/approve", {
      method: "POST",
    });
    notifyStoreUpdated();
    return out;
  },

  getEvents() {
    return request<EventItem[]>("/events");
  },

  async createEvent(payload: { name: string; start_date: string; end_date: string; uplift_pct: number }) {
    const out = await request<EventItem>("/events", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    notifyStoreUpdated();
    return out;
  },

  async deleteEvent(eventId: number) {
    const out = await request<{ deleted: boolean }>(`/events/${eventId}`, { method: "DELETE" });
    notifyStoreUpdated();
    return out;
  },

  async upsertStock(payload: {
    product_id: string;
    product_name: string;
    category: string;
    pack_size: number;
    current_stock: number;
    reorder_level: number;
    unit_cost: number;
    mrp?: number;
    expiry_date?: string;
    lead_time_days: number;
    on_order_qty?: number;
  }) {
    const out = await request<{ product_id: string; status: string }>("/stock", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    notifyStoreUpdated();
    return out;
  },

  async patchStock(
    productId: string,
    payload: {
      current_stock?: number;
      add_received_qty?: number;
      reorder_level?: number;
      unit_cost?: number;
      mrp?: number;
      expiry_date?: string;
      lead_time_days?: number;
      pack_size?: number;
    }
  ) {
    const out = await request<{ product_id: string; current_stock: number; status: string }>(
      `/stock/${encodeURIComponent(productId)}`,
      {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      }
    );
    notifyStoreUpdated();
    return out;
  },

  async archiveStock(productId: string) {
    const out = await request<{ archived: boolean }>(`/stock/${encodeURIComponent(productId)}`, {
      method: "DELETE",
    });
    notifyStoreUpdated();
    return out;
  },

  async reportShortage(productId: string, note = "") {
    const out = await request<{ reported: boolean; notification_id: number }>(
      `/stock/${encodeURIComponent(productId)}/shortage`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ note }),
      }
    );
    notifyStoreUpdated();
    return out;
  },

  getDues() {
    return request<DueItem[]>("/dues");
  },

  async createDue(payload: {
    party_name: string;
    direction: "to_collect" | "to_pay";
    amount: number;
    due_date: string;
    notes?: string;
  }) {
    const out = await request<DueItem>("/dues", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    notifyStoreUpdated();
    return out;
  },

  async patchDue(dueId: number, is_settled: boolean) {
    const out = await request<DueItem>(`/dues/${dueId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ is_settled }),
    });
    notifyStoreUpdated();
    return out;
  },

  async login(
    input:
      | UserRole
      | {
          role: UserRole;
          pin?: string;
          owner_name?: string;
          shop_name?: string;
          state?: string;
          warehouse_phone?: string;
          owner_whatsapp_phone?: string;
          whatsapp_opt_in?: boolean;
          bot_language?: "en" | "hi" | "or";
          password?: string;
          verify_existing?: boolean;
        },
    pin = ""
  ) {
    const body = typeof input === "string" ? { role: input, pin } : input;
    const out = await request<
      {
        role: UserRole;
        display_name: string;
        permissions: string[];
      } & ShopProfile
    >("/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    notifyStoreUpdated();
    return out;
  },

  getNotifications() {
    return request<NotificationItem[]>("/notifications");
  },

  async runAgentCheck() {
    const out = await request<{ alerts_created: number; notifications: NotificationItem[] }>("/agent/run", {
      method: "POST",
    });
    notifyStoreUpdated();
    return out;
  },

  getWhatsAppStatus() {
    return request<WhatsAppBotStatus>("/whatsapp/status");
  },

  async notifyOwnerWhatsApp() {
    const out = await request<WhatsAppBotStatus>("/whatsapp/notify-owner", {
      method: "POST",
    });
    notifyStoreUpdated();
    return out;
  },

  async sendWhatsAppDispatch(payload: { dispatch_id?: number; budget_cap?: number } = {}) {
    const out = await request<WhatsAppBotStatus>("/whatsapp/dispatch/send", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    notifyStoreUpdated();
    return out;
  },

  async markDispatchDelivered(dispatchId: number) {
    const out = await request<WhatsAppBotStatus>(`/whatsapp/dispatch/${dispatchId}/delivered`, {
      method: "POST",
    });
    notifyStoreUpdated();
    return out;
  },

  async simulateWhatsAppInbound(payload: {
    sender_phone: string;
    text_body: string;
    button_id?: string;
    peer_hint?: "owner" | "supplier";
  }) {
    const out = await request<{
      handled: boolean;
      peer_role: string;
      dispatch_id?: number | null;
      reply_text: string;
      status?: WhatsAppBotStatus;
    }>("/whatsapp/sandbox/inbound", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    notifyStoreUpdated();
    return out;
  },
};
