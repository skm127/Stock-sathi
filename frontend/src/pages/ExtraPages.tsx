import React from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  AlertTriangle,
  Archive,
  BarChart3,
  CalendarPlus,
  CheckCircle2,
  Clock,
  Eye,
  EyeOff,
  IndianRupee,
  Package,
  PackagePlus,
  PauseCircle,
  Search,
  ShieldCheck,
  Sparkles,
  Tag,
  Trash2,
  TrendingDown,
  TrendingUp,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "@/api/client";
import { GlassCard } from "@/components/ui/GlassCard";
import { SpeakButton } from "@/components/ui/SpeakButton";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/StateViews";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { VoiceStockEntry } from "@/components/VoiceStockEntry";
import { useAutoSync } from "@/hooks/useAutoSync";
import type { AppLang } from "@/lib/i18n";
import { cn, formatINR, formatNumber } from "@/lib/utils";
import type {
  ActionItem,
  DueItem,
  EventItem,
  ExpiryAlert,
  SalesSummaryResponse,
  ShopProfile,
  UserRole,
} from "@/types";

export function MySalesPage({ lang = "en" }: { lang?: AppLang }) {
  const [summary, setSummary] = React.useState<SalesSummaryResponse | null>(null);
  const [events, setEvents] = React.useState<EventItem[]>([]);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);
  const [granularity, setGranularity] = React.useState<"weekly" | "monthly">("monthly");
  const [eventFormOpen, setEventFormOpen] = React.useState(false);
  const [evName, setEvName] = React.useState("Diwali");
  const [evStart, setEvStart] = React.useState("2026-12-20");
  const [evEnd, setEvEnd] = React.useState("2026-12-26");
  const [evUplift, setEvUplift] = React.useState("30");
  const [savingEv, setSavingEv] = React.useState(false);

  const loadData = React.useCallback(async (silent = false) => {
    if (!silent) setLoading(true);
    setError(null);
    try {
      const [s, ev] = await Promise.all([
        api.getSalesSummary(lang),
        api.getEvents().catch(() => []),
      ]);
      setSummary(s);
      setEvents(ev);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to load sales summary";
      if (msg.includes("404") || msg.toLowerCase().includes("no sales")) {
        setSummary(null);
      } else {
        setError(msg);
      }
    } finally {
      setLoading(false);
    }
  }, [lang]);

  React.useEffect(() => {
    loadData(false);
  }, [loadData]);

  useAutoSync(() => {
    void loadData(true);
  });

  const handleAddEvent = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavingEv(true);
    try {
      await api.createEvent({
        name: evName,
        start_date: evStart,
        end_date: evEnd,
        uplift_pct: Number(evUplift) || 25,
      });
      setEventFormOpen(false);
      await loadData();
    } finally {
      setSavingEv(false);
    }
  };

  const handleDeleteEvent = async (id: number) => {
    await api.deleteEvent(id);
    await loadData();
  };

  if (loading) return <LoadingState message="Loading weekly & monthly sales growth..." />;
  if (error) return <ErrorState message={error} onRetry={loadData} />;
  if (!summary) {
    return (
      <EmptyState
        title="No Sales History Loaded Yet"
        description="Upload sales.csv or load the Sample Grocery Dataset to inspect growth trends and add upcoming festivals."
        icon={<BarChart3 className="h-6 w-6" />}
      />
    );
  }

  const chartData = granularity === "weekly" ? summary.weekly : summary.monthly;

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <p className="text-xs font-medium uppercase tracking-widest text-[#5EEAD4]">
            Growth &amp; Seasonality · Tell It What&apos;s Coming
          </p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-[#F4F5F7]">
            My Sales Growth &amp; Upcoming Events
          </h1>
          <p className="mt-1 text-sm text-[#A0A6B4]">
            Weekly and monthly sales growth, rising vs. declining items, and festival demand adjustments.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <SpeakButton text={summary.summary_text} lang={lang} />
          <button
            type="button"
            onClick={() => setEventFormOpen((v) => !v)}
            className="inline-flex items-center gap-2 rounded-xl bg-[#5EEAD4] px-4 py-2 text-xs font-semibold text-[#0B0D12]"
          >
            <CalendarPlus className="h-3.5 w-3.5" />
            Tell It What&apos;s Coming
          </button>
        </div>
      </div>

      {/* Add Festival / Wedding Week Form */}
      {eventFormOpen ? (
        <GlassCard className="space-y-4 border-[#5EEAD4]/35 p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-sm font-semibold text-[#F4F5F7]">
              Add Upcoming Festival or Local Wedding Week
            </h2>
            <div className="flex flex-wrap gap-1.5 text-xs">
              {["Raja Parba", "Durga Puja", "Diwali", "Local Wedding Week"].map((preset) => (
                <button
                  key={preset}
                  type="button"
                  onClick={() => setEvName(preset)}
                  className={cn(
                    "rounded-lg border px-2.5 py-1",
                    evName === preset
                      ? "border-[#5EEAD4]/40 bg-[#5EEAD4]/15 text-[#5EEAD4]"
                      : "border-white/15 bg-white/[0.04] text-[#A0A6B4]"
                  )}
                >
                  {preset}
                </button>
              ))}
            </div>
          </div>
          <form onSubmit={handleAddEvent} className="grid grid-cols-1 gap-3 sm:grid-cols-5">
            <input
              required
              value={evName}
              onChange={(e) => setEvName(e.target.value)}
              placeholder="Event name"
              className="rounded-xl border border-white/15 bg-[#0B0D12] px-3 py-2 text-xs text-[#F4F5F7] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5EEAD4]"
            />
            <input
              required
              type="date"
              value={evStart}
              onChange={(e) => setEvStart(e.target.value)}
              className="rounded-xl border border-white/15 bg-[#0B0D12] px-3 py-2 text-xs text-[#F4F5F7] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5EEAD4]"
            />
            <input
              required
              type="date"
              value={evEnd}
              onChange={(e) => setEvEnd(e.target.value)}
              className="rounded-xl border border-white/15 bg-[#0B0D12] px-3 py-2 text-xs text-[#F4F5F7] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5EEAD4]"
            />
            <input
              required
              type="number"
              min={0}
              max={200}
              value={evUplift}
              onChange={(e) => setEvUplift(e.target.value)}
              placeholder="Est. uplift %"
              className="rounded-xl border border-white/15 bg-[#0B0D12] px-3 py-2 text-xs text-[#F4F5F7] tabular focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5EEAD4]"
            />
            <button
              type="submit"
              disabled={savingEv}
              className="rounded-xl bg-[#5EEAD4] px-4 py-2 text-xs font-semibold text-[#0B0D12]"
            >
              {savingEv ? "Applying..." : "Apply Uplift"}
            </button>
          </form>
          <p className="text-[11px] text-[#A0A6B4]">
            If past sales contain this festival (e.g. Raja Parba, Durga Puja, Diwali), StockSaathi
            automatically uses historical uplift; otherwise your estimate is clearly labelled.
          </p>
        </GlassCard>
      ) : null}

      {/* Active Upcoming Events */}
      {events.length > 0 ? (
        <div className="flex flex-wrap gap-2.5">
          {events.map((ev) => (
            <div
              key={ev.id}
              className="inline-flex items-center gap-2.5 rounded-xl border border-[#5EEAD4]/35 bg-[#5EEAD4]/10 px-3.5 py-2 text-xs"
            >
              <span className="font-semibold text-[#5EEAD4]">
                {ev.name} (+{ev.uplift_pct}%)
              </span>
              <span className="text-[#A0A6B4]">
                {ev.start_date}..{ev.end_date} ·{" "}
                {ev.source === "historical" ? "from past sales" : "owner estimate"}
              </span>
              <button
                type="button"
                onClick={() => handleDeleteEvent(ev.id)}
                aria-label={`Remove ${ev.name}`}
                className="text-[#A0A6B4] hover:text-[#F87171]"
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </div>
          ))}
        </div>
      ) : null}

      {/* Summary & KPIs */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        <GlassCard className="p-5">
          <span className="text-xs text-[#A0A6B4]">Last 7-Day Sales</span>
          <p className="mt-2 text-2xl font-bold text-[#F4F5F7] tabular">
            {formatINR(summary.this_week_rev)}
          </p>
          <span
            className={cn(
              "mt-1 inline-block text-xs font-medium tabular",
              summary.wow_pct >= 0 ? "text-[#34D399]" : "text-[#F87171]"
            )}
          >
            {summary.wow_pct >= 0 ? "+" : ""}
            {summary.wow_pct}% vs prior 7 days
          </span>
        </GlassCard>

        <GlassCard className="p-5">
          <span className="text-xs text-[#A0A6B4]">Last 30-Day Sales</span>
          <p className="mt-2 text-2xl font-bold text-[#5EEAD4] tabular">
            {formatINR(summary.this_month_rev)}
          </p>
          <span
            className={cn(
              "mt-1 inline-block text-xs font-medium tabular",
              summary.mom_pct >= 0 ? "text-[#34D399]" : "text-[#F87171]"
            )}
          >
            {summary.mom_pct >= 0 ? "+" : ""}
            {summary.mom_pct}% vs prior 30 days
          </span>
        </GlassCard>

        <GlassCard className="p-5">
          <span className="text-xs text-[#A0A6B4]">Verified Summary</span>
          <p className="mt-2 text-xs leading-relaxed text-[#F4F5F7]">
            {summary.summary_text}
          </p>
        </GlassCard>
      </div>

      {/* Revenue Chart */}
      <GlassCard className="space-y-4 p-5">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold text-[#F4F5F7]">
            Revenue Trend (₹)
          </h2>
          <div className="inline-flex rounded-xl bg-black/40 p-1 text-xs">
            {(["weekly", "monthly"] as const).map((g) => (
              <button
                key={g}
                type="button"
                onClick={() => setGranularity(g)}
                className={cn(
                  "rounded-lg px-3 py-1 capitalize",
                  granularity === g
                    ? "bg-[#5EEAD4] font-semibold text-[#0B0D12]"
                    : "text-[#A0A6B4]"
                )}
              >
                {g}
              </button>
            ))}
          </div>
        </div>

        <div className="h-64 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={chartData} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
              <CartesianGrid stroke="rgba(255,255,255,0.06)" vertical={false} />
              <XAxis dataKey="period" tick={{ fill: "#A0A6B4", fontSize: 10 }} tickLine={false} />
              <YAxis tick={{ fill: "#A0A6B4", fontSize: 10 }} tickLine={false} axisLine={false} />
              <Tooltip
                contentStyle={{
                  backgroundColor: "#121621",
                  border: "1px solid rgba(255,255,255,0.12)",
                  borderRadius: "12px",
                  color: "#F4F5F7",
                  fontSize: "12px",
                }}
              />
              <Bar dataKey="revenue" fill="#5EEAD4" radius={[6, 6, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </GlassCard>

      {/* Rising vs Falling */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <GlassCard className="space-y-3 p-5">
          <div className="flex items-center gap-2 text-sm font-semibold text-[#34D399]">
            <TrendingUp className="h-4 w-4" /> Rising Products (&gt; +30%)
          </div>
          {summary.rising_products.length === 0 ? (
            <p className="text-xs text-[#A0A6B4]">No &gt;30% rising items flagged.</p>
          ) : (
            <div className="space-y-2">
              {summary.rising_products.map((p) => (
                <div
                  key={p.product_id}
                  className="flex items-center justify-between rounded-xl border border-white/10 bg-[#121621] px-3.5 py-2.5 text-xs"
                >
                  <span className="font-medium text-[#F4F5F7]">{p.product_name}</span>
                  <span className="font-semibold text-[#34D399] tabular">
                    +{formatNumber(p.pct_change, 1)}%
                  </span>
                </div>
              ))}
            </div>
          )}
        </GlassCard>

        <GlassCard className="space-y-3 p-5">
          <div className="flex items-center gap-2 text-sm font-semibold text-[#F87171]">
            <TrendingDown className="h-4 w-4" /> Declining Products (&lt; -30%)
          </div>
          {summary.falling_products.length === 0 ? (
            <p className="text-xs text-[#A0A6B4]">No &lt;-30% declining items flagged.</p>
          ) : (
            <div className="space-y-2">
              {summary.falling_products.map((p) => (
                <div
                  key={p.product_id}
                  className="flex items-center justify-between rounded-xl border border-white/10 bg-[#121621] px-3.5 py-2.5 text-xs"
                >
                  <span className="font-medium text-[#F4F5F7]">{p.product_name}</span>
                  <span className="font-semibold text-[#F87171] tabular">
                    {formatNumber(p.pct_change, 1)}%
                  </span>
                </div>
              ))}
            </div>
          )}
        </GlassCard>
      </div>

      {/* Shop Weekday Pattern & Unusual Changes */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <GlassCard className="space-y-3 p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-[#F4F5F7]">
                Weekly Shop Rhythm (Mon–Sun)
              </h2>
              <p className="text-xs text-[#A0A6B4]">
                Average daily shop revenue by weekday — helps plan pre-weekend stockups.
              </p>
            </div>
            {summary.weekday_pattern.length > 0 ? (
              (() => {
                const peak = summary.weekday_pattern.reduce((best, cur) =>
                  cur.avg_revenue > best.avg_revenue ? cur : best
                );
                return (
                  <span className="rounded-lg border border-[#5EEAD4]/30 bg-[#5EEAD4]/10 px-2.5 py-1 text-xs font-medium text-[#5EEAD4] tabular">
                    Busiest: {peak.day} ({peak.vs_avg_pct >= 0 ? "+" : ""}
                    {formatNumber(peak.vs_avg_pct, 0)}% vs avg)
                  </span>
                );
              })()
            ) : null}
          </div>
          {summary.weekday_pattern.length === 0 ? (
            <p className="text-xs text-[#A0A6B4]">No weekday pattern data available yet.</p>
          ) : (
            <div className="h-56 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={summary.weekday_pattern} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                  <CartesianGrid stroke="rgba(255,255,255,0.06)" vertical={false} />
                  <XAxis dataKey="day" tick={{ fill: "#A0A6B4", fontSize: 11 }} tickLine={false} />
                  <YAxis tick={{ fill: "#A0A6B4", fontSize: 10 }} tickLine={false} axisLine={false} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#121621",
                      border: "1px solid rgba(255,255,255,0.12)",
                      borderRadius: "12px",
                      color: "#F4F5F7",
                      fontSize: "12px",
                    }}
                    formatter={(val: number | string, _name, item) => [
                      `${formatINR(Number(val))}/day (${item?.payload?.vs_avg_pct >= 0 ? "+" : ""}${formatNumber(item?.payload?.vs_avg_pct ?? 0, 1)}% vs avg)`,
                      "Avg Revenue",
                    ]}
                  />
                  <Bar dataKey="avg_revenue" fill="#5EEAD4" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </GlassCard>

        <GlassCard className="space-y-3 p-5">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 text-sm font-semibold text-[#FBBF24]">
              <Sparkles className="h-4 w-4" />
              Detected Unusual Changes ({summary.unusual_changes.length})
            </div>
            <Link
              to="/festivals"
              className="text-xs font-medium text-[#5EEAD4] hover:underline"
            >
              View Festive Timelines →
            </Link>
          </div>
          {summary.unusual_changes.length === 0 ? (
            <p className="text-xs text-[#A0A6B4]">
              No sudden spikes, stockout zero-runs, or structural trend shifts detected.
            </p>
          ) : (
            <div className="max-h-56 space-y-2 overflow-y-auto pr-1">
              {summary.unusual_changes.map((u, idx) => (
                <Link
                  key={`${u.product_id}-${u.date}-${idx}`}
                  to={`/products/${u.product_id}`}
                  className="flex items-start justify-between gap-3 rounded-xl border border-white/10 bg-[#121621] px-3.5 py-2.5 text-xs transition-colors duration-150 hover:border-[#5EEAD4]/40"
                >
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-semibold text-[#F4F5F7]">{u.product_name}</span>
                      <span className="rounded bg-[#FBBF24]/15 px-1.5 py-0.5 text-[10px] font-medium text-[#FBBF24]">
                        {u.anomaly_type}
                      </span>
                    </div>
                    <p className="mt-1 text-[#A0A6B4]">{u.message}</p>
                  </div>
                  <span className="shrink-0 text-[11px] text-[#A0A6B4] tabular">{u.date}</span>
                </Link>
              ))}
            </div>
          )}
        </GlassCard>
      </div>
    </div>
  );
}

export function SlowStockPage() {
  const [items, setItems] = React.useState<ActionItem[]>([]);
  const [allItems, setAllItems] = React.useState<ActionItem[]>([]);
  const [expiryAlerts, setExpiryAlerts] = React.useState<ExpiryAlert[]>([]);
  const [loading, setLoading] = React.useState(true);
  const [expPid, setExpPid] = React.useState("");
  const [expDate, setExpDate] = React.useState("2026-12-22");
  const [savingExp, setSavingExp] = React.useState(false);

  const load = React.useCallback(async () => {
    try {
      const [actRes, pwRes] = await Promise.all([
        api.getActions(),
        api.getPriceWatch().catch(() => null),
      ]);
      setAllItems(actRes.items);
      setItems(actRes.items.filter((i) => i.status === "Slow" || i.status === "Dead"));
      setExpiryAlerts(pwRes?.expiry_alerts ?? []);
      if (actRes.items.length > 0) {
        setExpPid((prev) => prev || actRes.items[0].product_id);
      }
    } catch {
      setItems([]);
      setExpiryAlerts([]);
    } finally {
      setLoading(false);
    }
  }, []);

  React.useEffect(() => {
    load();
  }, [load]);

  useAutoSync(load);

  const handleSetExpiry = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!expPid || !expDate) return;
    setSavingExp(true);
    try {
      await api.patchStock(expPid, { expiry_date: expDate });
      await load();
    } finally {
      setSavingExp(false);
    }
  };

  const handleArchive = async (pid: string) => {
    await api.archiveStock(pid);
    await load();
  };

  if (loading) {
    return <LoadingState message="Checking expiring & slow-moving inventory..." />;
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-end">
        <div>
          <p className="text-xs font-medium uppercase tracking-widest text-[#5EEAD4]">
            Expiry Prevention · Stock Rescue
          </p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-[#F4F5F7]">
            Expiring &amp; Slow Stock Rescue
          </h1>
          <p className="mt-1 text-sm text-[#A0A6B4]">
            Reorders are paused or capped automatically for expiring batches and shelf-life overstock. Clear expiring units early at suggested rescue prices.
          </p>
        </div>
      </div>

      {/* Record Batch Expiry Date */}
      {allItems.length > 0 ? (
        <GlassCard className="p-4">
          <form onSubmit={handleSetExpiry} className="flex flex-wrap items-end gap-3 text-xs">
            <div className="min-w-52 flex-1">
              <label className="mb-1 block text-[11px] text-[#A0A6B4]">Log Batch Expiry Date (Auto-Pauses Reorders)</label>
              <select
                value={expPid}
                onChange={(e) => setExpPid(e.target.value)}
                className="w-full rounded-xl border border-white/15 bg-[#0B0D12] px-3 py-2 text-xs text-[#F4F5F7] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5EEAD4]"
              >
                {allItems.map((it) => (
                  <option key={it.product_id} value={it.product_id}>
                    {it.product_name} ({it.current_stock ?? 0} in stock)
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-[11px] text-[#A0A6B4]">Expiry Date</label>
              <input
                required
                type="date"
                value={expDate}
                onChange={(e) => setExpDate(e.target.value)}
                className="rounded-xl border border-white/15 bg-[#0B0D12] px-3 py-2 text-xs text-[#F4F5F7] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5EEAD4]"
              />
            </div>
            <button
              type="submit"
              disabled={savingExp}
              className="rounded-xl bg-[#5EEAD4] px-4 py-2 text-xs font-semibold text-[#0B0D12]"
            >
              {savingExp ? "Updating..." : "Save Expiry & Recalculate Orders"}
            </button>
          </form>
        </GlassCard>
      ) : null}

      {/* Expiring Soon & Shelf-Life Overstock */}
      <GlassCard className="space-y-3 border-[#F87171]/25 bg-[#F87171]/[0.03] p-5">
        <div className="flex items-center gap-2 text-sm font-semibold text-[#F87171]">
          <Clock className="h-4 w-4" />
          Expiring Batches &amp; Shelf-Life Alerts ({expiryAlerts.length})
        </div>
        {expiryAlerts.length === 0 ? (
          <p className="text-xs text-[#A0A6B4]">
            No batches expiring within 30 days or stocked beyond 75% of shelf life.
          </p>
        ) : (
          <div className="surface-solid overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-white/10 bg-[#171C2B] text-[11px] uppercase text-[#A0A6B4]">
                <tr>
                  <th className="px-4 py-3">Product</th>
                  <th className="px-4 py-3 text-right">Expiry / Cover vs Shelf Life</th>
                  <th className="px-4 py-3 text-right">Units At Risk</th>
                  <th className="px-4 py-3 text-right">Loss Preventable</th>
                  <th className="px-4 py-3 text-right">Clearance Price</th>
                  <th className="px-4 py-3">Recommended Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/[0.06]">
                {expiryAlerts.map((ea) => (
                  <tr key={ea.product_id} className="hover:bg-white/[0.03]">
                    <td className="px-4 py-3">
                      <Link
                        to={`/products/${ea.product_id}`}
                        className="font-semibold text-[#F4F5F7] hover:text-[#5EEAD4]"
                      >
                        {ea.product_name}
                      </Link>
                      <span className="block text-[11px] text-[#A0A6B4]">{ea.category}</span>
                    </td>
                    <td className="px-4 py-3 text-right tabular">
                      {ea.days_to_expiry !== null ? (
                        <span className="font-semibold text-[#F87171]">
                          {ea.days_to_expiry <= 0 ? "Expired" : `${ea.days_to_expiry}d left`} ({ea.expiry_date})
                        </span>
                      ) : (
                        <span className="text-[#FBBF24]">
                          {ea.days_of_cover >= 900 ? "No recent sales" : `${ea.days_of_cover}d cover`} / {ea.shelf_life_days}d shelf
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-right font-semibold text-[#F4F5F7] tabular">
                      {ea.at_risk_units} pcs
                    </td>
                    <td className="px-4 py-3 text-right font-semibold text-[#F87171] tabular">
                      {formatINR(ea.at_risk_cost)}
                    </td>
                    <td className="px-4 py-3 text-right font-semibold text-[#5EEAD4] tabular">
                      {formatINR(ea.rescue_price)}
                    </td>
                    <td className="max-w-xs px-4 py-3 text-[11px] text-[#A0A6B4]">{ea.action_hint}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </GlassCard>

      {items.length === 0 ? (
        <EmptyState
          title="No Slow or Dead Stock Detected"
          description="Upload your shop CSVs or load the Sample Grocery Dataset on the Upload screen to inspect tied-up cash."
          icon={<PauseCircle className="h-6 w-6" />}
        />
      ) : (
        <div className="surface-solid overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-white/10 bg-[#171C2B] text-[11px] uppercase text-[#A0A6B4]">
              <tr>
                <th className="px-4 py-3">Product</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3 text-right">Stock</th>
                <th className="px-4 py-3 text-right">Days Idle</th>
                <th className="px-4 py-3 text-right">Cash Tied Up</th>
                <th className="px-4 py-3 text-right">Rescue Price (≥ Cost)</th>
                <th className="px-4 py-3 text-right">Recoverable</th>
                <th className="px-4 py-3 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.06]">
              {items.map((item) => {
                const disc = item.status === "Dead" ? 0.75 : 0.85;
                const clearancePrice = Math.max(
                  item.unit_cost,
                  Math.round(item.selling_price * disc)
                );
                const recoverable = (item.current_stock ?? 0) * clearancePrice;
                return (
                  <tr key={item.product_id} className="hover:bg-white/[0.03]">
                    <td className="px-4 py-3">
                      <span className="block font-medium text-[#F4F5F7]">
                        {item.product_name}
                      </span>
                      <span className="text-[11px] text-[#A0A6B4]">
                        {item.product_id} · {item.category}
                      </span>
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge status={item.status} />
                    </td>
                    <td className="px-4 py-3 text-right tabular">
                      {item.current_stock ?? "—"}
                    </td>
                    <td className="px-4 py-3 text-right tabular">
                      {item.days_since_last_sale ?? "—"}d
                    </td>
                    <td className="px-4 py-3 text-right font-semibold text-[#FBBF24] tabular">
                      {formatINR(item.cash_tied_up)}
                    </td>
                    <td className="px-4 py-3 text-right tabular">
                      <span className="inline-flex items-center gap-1 text-[#5EEAD4]">
                        <Tag className="h-3 w-3" />
                        {formatINR(clearancePrice)}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-right font-medium text-[#34D399] tabular">
                      {formatINR(recoverable)}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <button
                        type="button"
                        onClick={() => handleArchive(item.product_id)}
                        className="inline-flex items-center gap-1 rounded-lg border border-white/15 bg-white/[0.05] px-2.5 py-1 text-[11px] text-[#A0A6B4] hover:text-[#F87171]"
                      >
                        <Archive className="h-3 w-3" /> Archive
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

export function DuesPage() {
  const [dues, setDues] = React.useState<DueItem[]>([]);
  const [loading, setLoading] = React.useState(true);
  const [party, setParty] = React.useState("");
  const [direction, setDirection] = React.useState<"to_pay" | "to_collect">("to_pay");
  const [amount, setAmount] = React.useState("");
  const [dueDate, setDueDate] = React.useState("2026-12-18");
  const [notes, setNotes] = React.useState("");

  const loadDues = React.useCallback((silent = false) => {
    if (!silent) setLoading(true);
    api
      .getDues()
      .then(setDues)
      .catch(() => setDues([]))
      .finally(() => setLoading(false));
  }, []);

  React.useEffect(() => {
    loadDues(false);
  }, [loadDues]);

  useAutoSync(() => loadDues(true));

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!party.trim() || !Number(amount)) return;
    await api.createDue({
      party_name: party.trim(),
      direction,
      amount: Number(amount),
      due_date: dueDate,
      notes,
    });
    setParty("");
    setAmount("");
    setNotes("");
    loadDues();
  };

  const toggleSettled = async (due: DueItem) => {
    await api.patchDue(due.id, !due.is_settled);
    loadDues();
  };

  const toCollect = dues
    .filter((d) => d.direction === "to_collect" && !d.is_settled)
    .reduce((s, d) => s + d.amount, 0);
  const toPay = dues
    .filter((d) => d.direction === "to_pay" && !d.is_settled)
    .reduce((s, d) => s + d.amount, 0);

  if (loading) return <LoadingState message="Loading market due ledger..." />;

  return (
    <div className="space-y-6">
      <div>
        <p className="text-xs font-medium uppercase tracking-widest text-[#5EEAD4]">
          Cashflow Ledger · Connects to Money Planner
        </p>
        <h1 className="mt-1 text-2xl font-semibold tracking-tight text-[#F4F5F7]">
          Market Due Payments
        </h1>
        <p className="mt-1 text-sm text-[#A0A6B4]">
          Track party receivables (&ldquo;To Collect&rdquo;) and supplier payables
          (&ldquo;To Pay&rdquo;), sorted overdue first. Unpaid supplier dues can be
          subtracted in Money Planner.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <GlassCard className="p-5">
          <span className="text-xs text-[#A0A6B4]">Total To Collect</span>
          <p className="mt-1.5 text-2xl font-bold text-[#34D399] tabular">
            {formatINR(toCollect)}
          </p>
        </GlassCard>
        <GlassCard className="p-5">
          <span className="text-xs text-[#A0A6B4]">Total To Pay Suppliers</span>
          <p className="mt-1.5 text-2xl font-bold text-[#F87171] tabular">
            {formatINR(toPay)}
          </p>
        </GlassCard>
      </div>

      <GlassCard className="p-5">
        <form onSubmit={handleAdd} className="grid grid-cols-1 gap-3 sm:grid-cols-5">
          <input
            required
            value={party}
            onChange={(e) => setParty(e.target.value)}
            placeholder="Party / Supplier name"
            className="rounded-xl border border-white/15 bg-[#0B0D12] px-3 py-2 text-xs text-[#F4F5F7] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5EEAD4]"
          />
          <select
            value={direction}
            onChange={(e) => setDirection(e.target.value as "to_pay" | "to_collect")}
            className="rounded-xl border border-white/15 bg-[#0B0D12] px-3 py-2 text-xs text-[#F4F5F7] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5EEAD4]"
          >
            <option value="to_pay">To Pay (Supplier)</option>
            <option value="to_collect">To Collect (Customer)</option>
          </select>
          <input
            required
            type="number"
            min={1}
            value={amount}
            onChange={(e) => setAmount(e.target.value)}
            placeholder="Amount (₹)"
            className="rounded-xl border border-white/15 bg-[#0B0D12] px-3 py-2 text-xs text-[#F4F5F7] tabular focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5EEAD4]"
          />
          <input
            required
            type="date"
            value={dueDate}
            onChange={(e) => setDueDate(e.target.value)}
            className="rounded-xl border border-white/15 bg-[#0B0D12] px-3 py-2 text-xs text-[#F4F5F7] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5EEAD4]"
          />
          <button
            type="submit"
            className="rounded-xl bg-[#5EEAD4] px-4 py-2 text-xs font-semibold text-[#0B0D12]"
          >
            Add Due Entry
          </button>
        </form>
      </GlassCard>

      {dues.length === 0 ? (
        <EmptyState
          title="No Dues Recorded Yet"
          description="Add supplier bills to pay or customer credit to collect above."
          icon={<IndianRupee className="h-6 w-6" />}
        />
      ) : (
        <div className="surface-solid overflow-hidden">
          <table className="w-full text-left text-xs">
            <thead className="bg-[#171C2B] text-[11px] uppercase text-[#A0A6B4]">
              <tr>
                <th className="px-4 py-3">Party</th>
                <th className="px-4 py-3">Type</th>
                <th className="px-4 py-3">Due Date</th>
                <th className="px-4 py-3 text-right">Amount</th>
                <th className="px-4 py-3 text-right">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.06]">
              {dues.map((d) => (
                <tr key={d.id} className={d.is_settled ? "opacity-50" : undefined}>
                  <td className="px-4 py-3 font-medium text-[#F4F5F7]">{d.party_name}</td>
                  <td className="px-4 py-3">
                    <span
                      className={cn(
                        "rounded-full border px-2 py-0.5 text-[11px]",
                        d.direction === "to_pay"
                          ? "border-[#F87171]/35 bg-[#F87171]/10 text-[#F87171]"
                          : "border-[#34D399]/35 bg-[#34D399]/10 text-[#34D399]"
                      )}
                    >
                      {d.direction === "to_pay" ? "To Pay" : "To Collect"}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-[#A0A6B4] tabular">{d.due_date}</td>
                  <td className="px-4 py-3 text-right font-semibold text-[#F4F5F7] tabular">
                    {formatINR(d.amount)}
                  </td>
                  <td className="px-4 py-3 text-right">
                    <button
                      type="button"
                      onClick={() => toggleSettled(d)}
                      className={cn(
                        "rounded-lg border px-2.5 py-1 text-[11px] font-medium",
                        d.is_settled
                          ? "border-[#34D399]/40 bg-[#34D399]/10 text-[#34D399]"
                          : "border-white/15 bg-white/[0.05] text-[#F4F5F7]"
                      )}
                    >
                      {d.is_settled ? "Settled" : "Mark Settled"}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

/**
 * Employee mobile-first stock check view.
 * Calls GET /actions?role=employee so unit_cost, margins, dues, and sales totals are hidden.
 */
export function EmployeeStockPage({ lang = "en" }: { lang?: AppLang }) {
  const [items, setItems] = React.useState<ActionItem[]>([]);
  const [search, setSearch] = React.useState("");
  const [loading, setLoading] = React.useState(true);
  const [feedback, setFeedback] = React.useState<string | null>(null);

  const loadFloor = React.useCallback(() => {
    api
      .getActions({ role: "employee" })
      .then((res) => setItems(res.items))
      .catch(() => setItems([]))
      .finally(() => setLoading(false));
  }, []);

  React.useEffect(() => {
    loadFloor();
  }, [loadFloor]);

  useAutoSync(loadFloor);

  const handleReceivePack = async (item: ActionItem) => {
    const qty = Math.max(1, item.pack_size);
    const updated = await api.patchStock(item.product_id, { add_received_qty: qty });
    setFeedback(`Added +${qty} units to ${item.product_name} (now ${updated.current_stock} units).`);
    loadFloor();
  };

  const handleReportShortage = async (item: ActionItem) => {
    await api.reportShortage(item.product_id, `Shelf shortage reported by store employee`);
    setFeedback(`Shortage alert sent to shop owner for ${item.product_name}.`);
  };

  const visible = items.filter((item) => {
    if (!search.trim()) return true;
    const q = search.trim().toLowerCase();
    return (
      item.product_name.toLowerCase().includes(q) ||
      item.product_id.toLowerCase().includes(q)
    );
  });

  if (loading) {
    return <LoadingState message="Loading shelf stock list..." />;
  }

  return (
    <div className="mx-auto max-w-2xl space-y-5">
      <div>
        <p className="text-xs font-medium uppercase tracking-widest text-[#5EEAD4]">
          Employee Floor View
        </p>
        <h1 className="mt-1 text-2xl font-semibold tracking-tight text-[#F4F5F7]">
          Check Stock &amp; Report Shortages
        </h1>
        <p className="mt-1 text-xs text-[#A0A6B4]">
          Tap an item to record received packs or alert the owner of a shelf shortage.
          Purchase costs, profit margins, dues, and sales totals are hidden.
        </p>
      </div>

      {feedback ? (
        <GlassCard className="flex items-center justify-between border-[#5EEAD4]/40 bg-[#5EEAD4]/10 px-4 py-3 text-xs text-[#5EEAD4]">
          <span className="flex items-center gap-2">
            <CheckCircle2 className="h-4 w-4" />
            {feedback}
          </span>
          <button
            type="button"
            onClick={() => setFeedback(null)}
            className="text-[#F4F5F7] hover:underline"
          >
            Dismiss
          </button>
        </GlassCard>
      ) : null}

      <VoiceStockEntry
        items={items}
        lang={lang}
        onApplied={(msg) => {
          setFeedback(msg);
          loadFloor();
        }}
      />

      <div className="relative">
        <Search className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-[#A0A6B4]" />
        <input
          type="search"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search product name or SKU..."
          className="w-full rounded-2xl border border-white/15 bg-[#121621] py-3.5 pr-4 pl-10 text-sm text-[#F4F5F7] placeholder:text-[#A0A6B4]/60 focus:border-[#5EEAD4] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5EEAD4]"
        />
      </div>

      {visible.length === 0 ? (
        <EmptyState
          title="No Products Loaded"
          description="Ask the shop owner to upload inventory CSVs or load the sample dataset."
        />
      ) : (
        <div className="space-y-3">
          {visible.slice(0, 25).map((item) => (
            <GlassCard key={item.product_id} className="space-y-3 p-4">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <h2 className="text-base font-semibold text-[#F4F5F7]">
                    {item.product_name}
                  </h2>
                  <p className="text-xs text-[#A0A6B4]">
                    {item.product_id} · {item.category}
                  </p>
                </div>
                <StatusBadge status={item.status} />
              </div>

              <div className="flex items-center justify-between rounded-xl bg-[#0B0D12]/80 px-3.5 py-2.5 text-sm">
                <span className="text-[#A0A6B4]">Current Stock</span>
                <span className="text-lg font-bold text-[#F4F5F7] tabular">
                  {item.current_stock !== null ? formatNumber(item.current_stock, 0) : "—"} units
                </span>
              </div>

              <div className="grid grid-cols-2 gap-2.5">
                <button
                  type="button"
                  onClick={() => handleReceivePack(item)}
                  className="flex min-h-12 items-center justify-center gap-2 rounded-xl bg-[#5EEAD4] px-3 py-2.5 text-xs font-semibold text-[#0B0D12]"
                >
                  <PackagePlus className="h-4 w-4" />
                  +1 Box ({item.pack_size})
                </button>
                <button
                  type="button"
                  onClick={() => handleReportShortage(item)}
                  className="flex min-h-12 items-center justify-center gap-2 rounded-xl border border-[#F87171]/35 bg-[#F87171]/10 px-3 py-2.5 text-xs font-semibold text-[#F87171]"
                >
                  <AlertTriangle className="h-4 w-4" />
                  Report Shortage
                </button>
              </div>
            </GlassCard>
          ))}
        </div>
      )}
    </div>
  );
}

const INDIAN_STATES = [
  "Odisha",
  "West Bengal",
  "Maharashtra",
  "Gujarat",
  "Tamil Nadu",
  "Karnataka",
  "Uttar Pradesh & North India",
  "All India",
];

export function LoginPage({
  role,
  profile,
  standalone = false,
  onRoleChange,
  onAuthenticated,
  onProfileSaved,
}: {
  role: UserRole;
  profile?: ShopProfile | null;
  standalone?: boolean;
  onRoleChange: (r: UserRole) => void;
  onAuthenticated?: () => void;
  onProfileSaved?: () => void;
}) {
  const navigate = useNavigate();
  const [authTab, setAuthTab] = React.useState<"register" | "signin">(
    profile?.is_configured && profile?.has_password ? "signin" : "register"
  );
  const [ownerName, setOwnerName] = React.useState(profile?.owner_name || "");
  const [shopName, setShopName] = React.useState(profile?.shop_name || "");
  const [state, setState] = React.useState(profile?.state || "Odisha");
  const [warehousePhone, setWarehousePhone] = React.useState(profile?.warehouse_phone || "");
  const [ownerWhatsappPhone, setOwnerWhatsappPhone] = React.useState(
    profile?.owner_whatsapp_phone || ""
  );
  const [whatsappOptIn, setWhatsappOptIn] = React.useState(Boolean(profile?.whatsapp_opt_in));
  const [botLanguage, setBotLanguage] = React.useState<"en" | "hi" | "or">(
    profile?.bot_language || "en"
  );
  const [password, setPassword] = React.useState("");
  const [showPw, setShowPw] = React.useState(false);
  const [saving, setSaving] = React.useState(false);
  const [errorMsg, setErrorMsg] = React.useState<string | null>(null);

  React.useEffect(() => {
    if (profile?.is_configured) {
      setOwnerName(profile.owner_name);
      setShopName(profile.shop_name);
      setState(profile.state);
      setWarehousePhone(profile.warehouse_phone);
      setOwnerWhatsappPhone(profile.owner_whatsapp_phone || "");
      setWhatsappOptIn(Boolean(profile.whatsapp_opt_in));
      setBotLanguage(profile.bot_language || "en");
      if (profile.has_password) {
        setAuthTab("signin");
      }
    }
  }, [profile]);

  const finishAuth = (nextRole: UserRole, dest: string) => {
    onRoleChange(nextRole);
    onAuthenticated?.();
    onProfileSaved?.();
    navigate(dest);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setErrorMsg(null);
    try {
      await api.login({
        role: "owner",
        owner_name: ownerName,
        shop_name: shopName,
        state,
        warehouse_phone: warehousePhone,
        owner_whatsapp_phone: ownerWhatsappPhone,
        whatsapp_opt_in: whatsappOptIn,
        bot_language: botLanguage,
        password,
        verify_existing: authTab === "signin" && Boolean(profile?.has_password),
      });
      finishAuth("owner", "/");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Could not sign in");
    } finally {
      setSaving(false);
    }
  };

  const handleQuickDemo = async () => {
    setSaving(true);
    setErrorMsg(null);
    try {
      await api.login({
        role: "owner",
        owner_name: "Ramesh Mohanty",
        shop_name: "Mohanty Kirana & Provision Store",
        state: "Odisha",
        warehouse_phone: "919876543210",
        owner_whatsapp_phone: "919811112222",
        whatsapp_opt_in: true,
        bot_language: "en",
        password: "",
      });
      finishAuth("owner", "/");
    } catch {
      finishAuth("owner", "/");
    } finally {
      setSaving(false);
    }
  };

  const selectEmployee = async () => {
    try {
      await api.login("employee");
    } catch {
      // Allow local switch
    }
    finishAuth("employee", "/employee-stock");
  };

  return (
    <div
      className={cn(
        "relative flex items-center justify-center px-4 py-8",
        standalone ? "min-h-screen bg-[#0B0D12] text-[#F4F5F7]" : "py-8"
      )}
    >
      {standalone ? (
        <>
          <div
            aria-hidden="true"
            className="pointer-events-none fixed -top-40 -left-32 h-[30rem] w-[30rem] rounded-full bg-[#5EEAD4]/[0.09] blur-[130px]"
          />
          <div
            aria-hidden="true"
            className="pointer-events-none fixed -bottom-44 -right-32 h-[32rem] w-[32rem] rounded-full bg-sky-400/[0.06] blur-[140px]"
          />
        </>
      ) : null}

      <div className="relative z-10 w-full max-w-2xl space-y-5">
        <div className="flex items-center justify-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-2xl border border-[#5EEAD4]/40 bg-[#5EEAD4]/15 text-[#5EEAD4]">
            <Package className="h-5 w-5" />
          </div>
          <div>
            <span className="block text-xl font-bold tracking-tight text-[#F4F5F7]">
              StockSaathi
            </span>
            <span className="block text-xs text-[#5EEAD4]">
              AI MSME Inventory, Festival Prep &amp; Margin Guard
            </span>
          </div>
        </div>

        <GlassCard className="space-y-6 p-7">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h1 className="text-xl font-semibold text-[#F4F5F7]">
                {authTab === "signin" ? "Shop Owner Sign In" : "Shop Owner Setup & Sign In"}
              </h1>
              <p className="mt-0.5 text-xs text-[#A0A6B4]">
                Enter your name, shop name, password &amp; state so StockSaathi tailors festivals, prices &amp; warehouse WhatsApp orders automatically.
              </p>
            </div>
            <div className="inline-flex rounded-xl border border-white/10 bg-black/40 p-1 text-xs">
              <button
                type="button"
                onClick={() => setAuthTab("signin")}
                className={cn(
                  "rounded-lg px-3 py-1.5 font-medium transition-colors duration-150",
                  authTab === "signin" ? "bg-[#5EEAD4] text-[#0B0D12]" : "text-[#A0A6B4]"
                )}
              >
                Sign In
              </button>
              <button
                type="button"
                onClick={() => setAuthTab("register")}
                className={cn(
                  "rounded-lg px-3 py-1.5 font-medium transition-colors duration-150",
                  authTab === "register" ? "bg-[#5EEAD4] text-[#0B0D12]" : "text-[#A0A6B4]"
                )}
              >
                Setup / Change Store
              </button>
            </div>
          </div>

          {errorMsg ? (
            <div className="rounded-xl border border-[#F87171]/40 bg-[#F87171]/10 px-4 py-2.5 text-xs text-[#F87171]">
              {errorMsg}
            </div>
          ) : null}

          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs text-[#A0A6B4]">Shop Owner Name</label>
                <input
                  required
                  value={ownerName}
                  onChange={(e) => setOwnerName(e.target.value)}
                  placeholder="e.g. Ramesh Mohanty"
                  className="w-full rounded-xl border border-white/15 bg-[#0B0D12] px-3.5 py-2.5 text-xs text-[#F4F5F7] focus:border-[#5EEAD4] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5EEAD4]"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-[#A0A6B4]">Shop Name</label>
                <input
                  required
                  value={shopName}
                  onChange={(e) => setShopName(e.target.value)}
                  placeholder="e.g. Mohanty Kirana Store"
                  className="w-full rounded-xl border border-white/15 bg-[#0B0D12] px-3.5 py-2.5 text-xs text-[#F4F5F7] focus:border-[#5EEAD4] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5EEAD4]"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-[#A0A6B4]">State / Region (For Local Festivals)</label>
                <select
                  value={state}
                  onChange={(e) => setState(e.target.value)}
                  className="w-full rounded-xl border border-white/15 bg-[#0B0D12] px-3.5 py-2.5 text-xs text-[#F4F5F7] focus:border-[#5EEAD4] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5EEAD4]"
                >
                  {INDIAN_STATES.map((s) => (
                    <option key={s} value={s}>
                      {s}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs text-[#A0A6B4]">Warehouse / Supplier WhatsApp</label>
                <input
                  value={warehousePhone}
                  onChange={(e) => setWarehousePhone(e.target.value)}
                  placeholder="e.g. 919876543210"
                  className="w-full rounded-xl border border-white/15 bg-[#0B0D12] px-3.5 py-2.5 text-xs text-[#F4F5F7] tabular focus:border-[#5EEAD4] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5EEAD4]"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-[#A0A6B4]">Owner Personal WhatsApp (Bot Approvals)</label>
                <input
                  value={ownerWhatsappPhone}
                  onChange={(e) => setOwnerWhatsappPhone(e.target.value)}
                  placeholder="e.g. 919811112222"
                  className="w-full rounded-xl border border-white/15 bg-[#0B0D12] px-3.5 py-2.5 text-xs text-[#F4F5F7] tabular focus:border-[#5EEAD4] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5EEAD4]"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-[#A0A6B4]">WhatsApp Bot Language</label>
                <select
                  value={botLanguage}
                  onChange={(e) => setBotLanguage(e.target.value as "en" | "hi" | "or")}
                  className="w-full rounded-xl border border-white/15 bg-[#0B0D12] px-3.5 py-2.5 text-xs text-[#F4F5F7] focus:border-[#5EEAD4] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5EEAD4]"
                >
                  <option value="en">English (EN)</option>
                  <option value="hi">Hindi (हिन्दी)</option>
                  <option value="or">Odia (ଓଡ଼ିଆ)</option>
                </select>
              </div>
            </div>

            <label className="flex cursor-pointer items-center gap-2.5 rounded-xl border border-white/10 bg-white/[0.03] px-3.5 py-2.5 text-xs text-[#A0A6B4]">
              <input
                type="checkbox"
                checked={whatsappOptIn}
                onChange={(e) => setWhatsappOptIn(e.target.checked)}
                className="h-4 w-4 rounded border-white/20 accent-[#5EEAD4]"
              />
              <span>
                Allow WhatsApp Bot to notify Owner WhatsApp for one-tap approvals (suppliers are never messaged until you approve).
              </span>
            </label>

            <div>
              <label className="mb-1 block text-xs text-[#A0A6B4]">Password</label>
              <div className="relative">
                <input
                  required
                  type={showPw ? "text" : "password"}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder={
                    authTab === "signin" && profile?.has_password
                      ? "Enter your store password"
                      : "Create or update your password"
                  }
                  className="w-full rounded-xl border border-white/15 bg-[#0B0D12] py-2.5 pr-10 pl-3.5 text-xs text-[#F4F5F7] focus:border-[#5EEAD4] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5EEAD4]"
                />
                <button
                  type="button"
                  onClick={() => setShowPw((v) => !v)}
                  aria-label={showPw ? "Hide password" : "Show password"}
                  className="absolute top-1/2 right-3 -translate-y-1/2 text-[#A0A6B4] hover:text-[#F4F5F7]"
                >
                  {showPw ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="submit"
                  disabled={saving}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-[#5EEAD4] px-5 py-2.5 text-xs font-semibold text-[#0B0D12] transition-opacity duration-150 hover:opacity-90"
                >
                  <ShieldCheck className="h-3.5 w-3.5" />
                  {saving ? "Activating State AI..." : `Enter ${state} Dashboard`}
                </button>
                <button
                  type="button"
                  onClick={handleQuickDemo}
                  className="rounded-xl border border-[#5EEAD4]/35 bg-[#5EEAD4]/10 px-3.5 py-2.5 text-xs font-medium text-[#5EEAD4] hover:bg-[#5EEAD4]/20"
                >
                  Demo Store Quick Sign-In
                </button>
              </div>

              <button
                type="button"
                onClick={selectEmployee}
                className={cn(
                  "rounded-xl border px-3.5 py-2.5 text-xs font-medium transition-colors duration-150",
                  role === "employee"
                    ? "border-[#5EEAD4]/50 bg-[#5EEAD4]/15 text-[#5EEAD4]"
                    : "border-white/15 bg-white/[0.04] text-[#A0A6B4] hover:text-[#F4F5F7]"
                )}
              >
                Employee Floor Login
              </button>
            </div>
          </form>
        </GlassCard>
      </div>
    </div>
  );
}
