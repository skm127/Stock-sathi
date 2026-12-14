import React from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  AlertTriangle,
  Archive,
  ArrowUpRight,
  Box,
  CalendarHeart,
  Edit3,
  Flame,
  Info,
  MessageSquareShare,
  Mic,
  PauseCircle,
  Plus,
  Search,
  Sparkles,
  TrendingDown,
  Upload,
  Wallet,
} from "lucide-react";
import { api } from "@/api/client";
import { GlassCard } from "@/components/ui/GlassCard";
import { SpeakButton } from "@/components/ui/SpeakButton";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/StateViews";
import { ConfidenceBadge, StatusBadge } from "@/components/ui/StatusBadge";
import { StockGauge } from "@/components/ui/StockGauge";
import { VoiceStockEntry } from "@/components/VoiceStockEntry";
import { WhyPanel } from "@/components/WhyPanel";
import { useAutoSync } from "@/hooks/useAutoSync";
import { UI_LABELS, type AppLang } from "@/lib/i18n";
import { cn, formatINR, formatNumber } from "@/lib/utils";
import type {
  ActionItem,
  ActionsResponse,
  FestiveTimelineResponse,
  MoneyLeakResponse,
  PriceWatchResponse,
  WarehouseDispatchResponse,
} from "@/types";

type FilterTab = "action_needed" | "Critical" | "Reorder" | "slow_dead" | "alerts" | "all";

export function TodayPage({
  lang = "en",
  simpleMode = false,
  onDatasetReady,
}: {
  lang?: AppLang;
  simpleMode?: boolean;
  onDatasetReady?: () => void;
}) {
  const navigate = useNavigate();
  const [data, setData] = React.useState<ActionsResponse | null>(null);
  const [moneyLeak, setMoneyLeak] = React.useState<MoneyLeakResponse | null>(null);
  const [festive, setFestive] = React.useState<FestiveTimelineResponse | null>(null);
  const [priceWatch, setPriceWatch] = React.useState<PriceWatchResponse | null>(null);
  const [dispatchPlan, setDispatchPlan] = React.useState<WarehouseDispatchResponse | null>(null);
  const [waSlipOpen, setWaSlipOpen] = React.useState(false);
  const [voiceOpen, setVoiceOpen] = React.useState(false);
  const [loading, setLoading] = React.useState(true);
  const [loadingSample, setLoadingSample] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [tab, setTab] = React.useState<FilterTab>("action_needed");
  const [search, setSearch] = React.useState("");
  const [selectedItem, setSelectedItem] = React.useState<ActionItem | null>(null);
  const [stockModalOpen, setStockModalOpen] = React.useState(false);
  const [editingId, setEditingId] = React.useState<string | null>(null);
  const [formPid, setFormPid] = React.useState("");
  const [formName, setFormName] = React.useState("");
  const [formCat, setFormCat] = React.useState("Groceries");
  const [formStock, setFormStock] = React.useState("0");
  const [formRol, setFormRol] = React.useState("20");
  const [formCost, setFormCost] = React.useState("100");
  const [formLt, setFormLt] = React.useState("5");
  const [formPack, setFormPack] = React.useState("10");
  const [formExpiry, setFormExpiry] = React.useState("");
  const [savingStock, setSavingStock] = React.useState(false);
  const t = UI_LABELS[lang];

  const loadActions = React.useCallback(async () => {
    setError(null);
    try {
      const [res, leakRes, festRes, pwRes, dispRes] = await Promise.all([
        api.getActions({ lang }),
        api.getMoneyLeak().catch(() => null),
        api.getFestiveTimeline().catch(() => null),
        api.getPriceWatch().catch(() => null),
        api.getWarehouseDispatch().catch(() => null),
      ]);
      setData(res);
      setMoneyLeak(leakRes);
      setFestive(festRes);
      setPriceWatch(pwRes);
      setDispatchPlan(dispRes);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to load actions";
      if (msg.toLowerCase().includes("no dataset") || msg.includes("404")) {
        setData(null);
        setMoneyLeak(null);
        setFestive(null);
        setPriceWatch(null);
        setDispatchPlan(null);
      } else {
        setError(msg);
      }
    } finally {
      setLoading(false);
    }
  }, [lang]);

  useAutoSync(loadActions);

  const handleApproveWarehouse = async () => {
    if (!dispatchPlan) return;
    if (dispatchPlan.warehouse_phone) {
      await api.sendWhatsAppDispatch();
      const updated = await api.getWarehouseDispatch();
      setDispatchPlan(updated);
      return;
    }
    const updated = await api.approveWarehouseDispatch();
    setDispatchPlan(updated);
    window.open(updated.wa_me_url, "_blank", "noopener,noreferrer");
  };

  const openAddModal = () => {
    setEditingId(null);
    setFormPid("");
    setFormName("");
    setFormCat("Groceries");
    setFormStock("20");
    setFormRol("15");
    setFormCost("100");
    setFormLt("5");
    setFormPack("10");
    setFormExpiry("");
    setStockModalOpen(true);
  };

  const openEditModal = (item: ActionItem) => {
    setEditingId(item.product_id);
    setFormPid(item.product_id);
    setFormName(item.product_name);
    setFormCat(item.category);
    setFormStock(String(item.current_stock ?? 0));
    setFormRol(String(item.file_reorder_level ?? 0));
    setFormCost(String(item.unit_cost ?? 0));
    setFormLt(String(item.lead_time_days ?? 7));
    setFormPack(String(item.pack_size ?? 1));
    setFormExpiry(item.expiry_date ?? "");
    setStockModalOpen(true);
  };

  const handleSaveStock = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavingStock(true);
    try {
      if (editingId) {
        await api.patchStock(editingId, {
          current_stock: Number(formStock) || 0,
          reorder_level: Number(formRol) || 0,
          unit_cost: Number(formCost) || 0,
          expiry_date: formExpiry.trim() || undefined,
          lead_time_days: Math.max(1, Number(formLt) || 7),
          pack_size: Math.max(1, Number(formPack) || 1),
        });
      } else {
        await api.upsertStock({
          product_id: formPid.trim(),
          product_name: formName.trim(),
          category: formCat.trim() || "Groceries",
          current_stock: Number(formStock) || 0,
          reorder_level: Number(formRol) || 0,
          unit_cost: Number(formCost) || 0,
          expiry_date: formExpiry.trim() || undefined,
          lead_time_days: Math.max(1, Number(formLt) || 7),
          pack_size: Math.max(1, Number(formPack) || 1),
        });
      }
      setStockModalOpen(false);
      setSelectedItem(null);
      await loadActions();
    } finally {
      setSavingStock(false);
    }
  };

  const handleArchiveItem = async (pid: string) => {
    await api.archiveStock(pid);
    setSelectedItem(null);
    await loadActions();
  };

  React.useEffect(() => {
    loadActions();
  }, [loadActions]);

  const handleLoadSample = async () => {
    setLoadingSample(true);
    setError(null);
    try {
      await api.loadSampleDataset();
      await loadActions();
      onDatasetReady?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load sample dataset");
    } finally {
      setLoadingSample(false);
    }
  };

  if (loading) {
    return <LoadingState message="Analyzing inventory and demand forecasts..." />;
  }

  if (error) {
    return <ErrorState message={error} onRetry={loadActions} />;
  }

  if (!data || data.items.length === 0) {
    return (
      <EmptyState
        title="No Shop Data Loaded Yet"
        description="Upload your sales, inventory, and product CSVs or load the 50-SKU seeded Indian grocery dataset to see what to reorder today."
        icon={<Upload className="h-6 w-6" />}
        action={
          <div className="flex flex-wrap items-center justify-center gap-3">
            <button
              type="button"
              onClick={handleLoadSample}
              disabled={loadingSample}
              className="inline-flex items-center gap-2 rounded-xl bg-[#5EEAD4] px-4 py-2.5 text-xs font-semibold text-[#0B0D12] transition-opacity duration-150 hover:opacity-90 disabled:opacity-50"
            >
              <Sparkles className="h-3.5 w-3.5" />
              {loadingSample ? "Loading Sample Dataset..." : "Load Sample Grocery Dataset (50 SKUs)"}
            </button>
            <Link
              to="/upload"
              className="rounded-xl border border-white/15 bg-white/[0.06] px-4 py-2.5 text-xs font-medium text-[#F4F5F7] transition-colors duration-150 hover:bg-white/[0.12]"
            >
              Upload Your CSVs
            </Link>
          </div>
        }
      />
    );
  }

  const filteredItems = data.items.filter((item) => {
    if (search.trim()) {
      const q = search.trim().toLowerCase();
      const match =
        item.product_name.toLowerCase().includes(q) ||
        item.product_id.toLowerCase().includes(q) ||
        item.category.toLowerCase().includes(q);
      if (!match) return false;
    }
    if (tab === "action_needed") {
      return item.status === "Critical" || item.status === "Reorder";
    }
    if (tab === "Critical" || tab === "Reorder") {
      return item.status === tab;
    }
    if (tab === "slow_dead") {
      return item.status === "Slow" || item.status === "Dead";
    }
    if (tab === "alerts") {
      return (
        item.status === "Insufficient Data" ||
        item.status === "Forecast Only" ||
        item.status === "Needs Stock Count" ||
        item.is_unknown_placeholder ||
        item.has_anomaly ||
        item.has_stockout_flag
      );
    }
    return true;
  });

  const { kpis } = data;
  const spokenSummary =
    lang === "hi"
      ? `आज ${kpis.critical_count} सामान तुरंत मँगवाने हैं और ${kpis.reorder_count} सामान जल्द मँगवाने हैं। कुल ऑर्डर खर्च ${Math.round(kpis.recommended_order_spend)} रुपये है और ${Math.round(kpis.cash_in_slow_dead)} रुपये धीमे माल में फँसे हैं।`
      : lang === "or"
        ? `ଆଜି ${kpis.critical_count}ଟି ଜିନିଷ ତୁରନ୍ତ କିଣିବାକୁ ଅଛି ଏବଂ ${kpis.reorder_count}ଟି ଶୀଘ୍ର ଅର୍ଡର କରିବାକୁ ଅଛି। ମୋଟ ଖର୍ଚ୍ଚ ${Math.round(kpis.recommended_order_spend)} ଟଙ୍କା।`
        : `${kpis.critical_count} items are critical to buy today, and ${kpis.reorder_count} need reorder soon. Total recommended order spend is ${Math.round(kpis.recommended_order_spend)} rupees, with ${Math.round(kpis.cash_in_slow_dead)} rupees tied in slow or dead stock.`;

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-end">
        <div>
          <p className="text-xs font-medium uppercase tracking-widest text-[#5EEAD4]">
            Today · {data.dataset_name}
          </p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-[#F4F5F7]">
            {t.todayTitle}
          </h1>
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          <SpeakButton text={spokenSummary} lang={lang} />
          <button
            type="button"
            onClick={() => setVoiceOpen((prev) => !prev)}
            className="inline-flex items-center gap-1.5 rounded-xl border border-white/15 bg-white/[0.05] px-3.5 py-2 text-xs font-medium text-[#F4F5F7] transition-colors duration-150 hover:bg-white/[0.1] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5EEAD4]"
          >
            <Mic className="h-3.5 w-3.5 text-[#5EEAD4]" />
            Voice Stock
          </button>
          <button
            type="button"
            onClick={() => setWaSlipOpen((prev) => !prev)}
            className="inline-flex items-center gap-1.5 rounded-xl border border-[#34D399]/35 bg-[#34D399]/10 px-3.5 py-2 text-xs font-medium text-[#34D399] transition-colors duration-150 hover:bg-[#34D399]/20 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5EEAD4]"
          >
            <MessageSquareShare className="h-3.5 w-3.5" />
            Warehouse WhatsApp ({dispatchPlan ? dispatchPlan.total_boxes : 0} boxes)
          </button>
          <button
            type="button"
            onClick={openAddModal}
            className="inline-flex items-center gap-1.5 rounded-xl border border-white/15 bg-white/[0.05] px-3.5 py-2 text-xs font-medium text-[#F4F5F7] transition-colors duration-150 hover:bg-white/[0.1]"
          >
            <Plus className="h-3.5 w-3.5 text-[#5EEAD4]" />
            Add Item
          </button>
          <Link
            to="/planner"
            className="inline-flex items-center gap-1.5 rounded-xl bg-[#5EEAD4] px-4 py-2 text-xs font-semibold text-[#0B0D12] transition-opacity duration-150 hover:opacity-90"
          >
            <Wallet className="h-3.5 w-3.5" />
            Fit to This Week&apos;s Budget
          </Link>
          <Link
            to="/upload"
            className="inline-flex items-center gap-1.5 rounded-xl border border-white/15 bg-white/[0.05] px-3.5 py-2 text-xs font-medium text-[#F4F5F7] transition-colors duration-150 hover:bg-white/[0.1]"
          >
            Data Health
          </Link>
        </div>
      </div>

      {/* Money Leak Meter Headline */}
      {moneyLeak ? (
        <GlassCard className="flex flex-col justify-between gap-3 border-[#F87171]/25 bg-[#F87171]/[0.04] px-5 py-3.5 md:flex-row md:items-center">
          <div className="flex flex-wrap items-center gap-x-5 gap-y-1 text-xs">
            <span className="inline-flex items-center gap-1.5 font-semibold text-[#F87171]">
              <Flame className="h-4 w-4" />
              Money Leak Meter:
            </span>
            <span className="text-[#F4F5F7] tabular">
              <strong>{formatINR(moneyLeak.margin_at_risk)}</strong> margin at risk
            </span>
            <span className="text-[#A0A6B4] tabular">
              <strong>{formatINR(moneyLeak.cash_stuck_in_slow)}</strong> stuck in slow stock
            </span>
            <span className="text-[#FBBF24] tabular" title={moneyLeak.label}>
              <strong>{formatINR(moneyLeak.estimated_missed_sales)}</strong> est. sales missed (stockouts)
            </span>
          </div>
          <Link
            to="/planner"
            className="shrink-0 text-xs font-semibold text-[#5EEAD4] hover:underline"
          >
            With ₹25,000, what would you buy? →
          </Link>
        </GlassCard>
      ) : null}

      {/* Upcoming Festive Prep Strip */}
      {festive && festive.events.length > 0 ? (
        <GlassCard className="flex flex-col justify-between gap-3 border-[#5EEAD4]/25 bg-[#5EEAD4]/[0.04] px-5 py-3 md:flex-row md:items-center">
          <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs">
            <span className="inline-flex items-center gap-1.5 font-semibold text-[#5EEAD4]">
              <CalendarHeart className="h-4 w-4" />
              Next Festive Prep:
            </span>
            <span className="font-semibold text-[#F4F5F7]">
              {festive.events[0].name}
            </span>
            <span className="rounded-md bg-white/[0.07] px-2 py-0.5 text-[11px] font-medium text-[#FBBF24] tabular">
              {festive.events[0].is_active_now
                ? "Active Now"
                : `In ${festive.events[0].days_until} days`}
            </span>
            <span className="text-[#A0A6B4] tabular">
              Order by <strong className="text-[#F4F5F7]">{festive.events[0].order_by_date}</strong> ·{" "}
              <strong className="text-[#5EEAD4]">
                {formatNumber(festive.events[0].total_extra_boxes, 0)} extra boxes
              </strong>{" "}
              ({formatINR(festive.events[0].total_extra_cost)})
            </span>
          </div>
          <Link
            to="/festivals"
            className="shrink-0 text-xs font-semibold text-[#5EEAD4] hover:underline"
          >
            Open Festive Timelines &amp; Stocks →
          </Link>
        </GlassCard>
      ) : null}

      {/* Expiring Stock Action Strip */}
      {priceWatch && priceWatch.expiry_alerts.length > 0 ? (
        <GlassCard className="flex flex-col justify-between gap-3 border-[#FBBF24]/30 bg-[#FBBF24]/[0.05] px-5 py-3 md:flex-row md:items-center">
          <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs">
            <span className="inline-flex items-center gap-1.5 font-semibold text-[#FBBF24]">
              <AlertTriangle className="h-4 w-4" />
              Expiry &amp; Shelf-Life Action ({priceWatch.expiry_alerts.length} SKUs):
            </span>
            <span className="text-[#F4F5F7]">
              {priceWatch.expiry_alerts
                .slice(0, 3)
                .map((e) =>
                  e.days_to_expiry !== null
                    ? `${e.product_name} (${e.days_to_expiry}d left, ${e.at_risk_units} pcs)`
                    : `${e.product_name} (${
                        e.days_of_cover >= 900 ? "No recent sales" : `${e.days_of_cover}d`
                      } / ${e.shelf_life_days}d shelf)`
                )
                .join(" · ")}
            </span>
            <span className="text-[#A0A6B4]">
              Reorders automatically paused/capped to prevent waste.
            </span>
          </div>
          <Link
            to="/slow-stock"
            className="shrink-0 text-xs font-semibold text-[#FBBF24] hover:underline"
          >
            Clear Expiring Stock →
          </Link>
        </GlassCard>
      ) : null}

      {/* Voice Stock Entry Drawer */}
      {voiceOpen ? (
        <VoiceStockEntry
          items={data.items}
          lang={lang}
          onApplied={() => loadActions()}
          onClose={() => setVoiceOpen(false)}
        />
      ) : null}

      {/* Automated Smart Warehouse WhatsApp Dispatch Queue */}
      {waSlipOpen && dispatchPlan ? (
        <GlassCard className="space-y-3 border-[#34D399]/30 bg-[#34D399]/[0.04] p-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-sm font-semibold text-[#F4F5F7]">
                Auto-Planned Warehouse Supply Dispatch — {dispatchPlan.shop_name} ({dispatchPlan.state})
              </h2>
              <p className="text-xs text-[#A0A6B4]">
                AI combines Critical + Reorder items + upcoming {dispatchPlan.state} festival prep with exact
                delivery-by dates. Earliest delivery needed:{" "}
                <strong className="text-[#FBBF24]">{dispatchPlan.earliest_delivery_date}</strong>.{" "}
                {dispatchPlan.last_approved_at
                  ? `Last approved: ${new Date(dispatchPlan.last_approved_at).toLocaleString()}`
                  : "Awaiting owner tap — never sends automatically."}
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={handleApproveWarehouse}
                className="inline-flex items-center gap-1.5 rounded-xl bg-[#34D399] px-4 py-2 text-xs font-semibold text-[#0B0D12] transition-opacity duration-150 hover:opacity-90"
              >
                <MessageSquareShare className="h-3.5 w-3.5" />
                {dispatchPlan.warehouse_phone
                  ? "Approve & Send via Bot"
                  : "Approve & Open WhatsApp"}
              </button>
              <Link
                to="/whatsapp-bot"
                className="rounded-xl border border-[#5EEAD4]/35 bg-[#5EEAD4]/10 px-3 py-2 text-xs font-medium text-[#5EEAD4] hover:bg-[#5EEAD4]/20"
              >
                Open Bot Console →
              </Link>
              <button
                type="button"
                onClick={() => setWaSlipOpen(false)}
                className="rounded-xl border border-white/15 bg-white/[0.05] px-3 py-2 text-xs text-[#A0A6B4] hover:text-[#F4F5F7]"
              >
                Close
              </button>
            </div>
          </div>
          <pre className="max-h-56 overflow-auto rounded-xl border border-white/10 bg-[#0B0D12] p-3 text-xs whitespace-pre-wrap text-[#F4F5F7] tabular">
            {dispatchPlan.message_text}
          </pre>
          {dispatchPlan.paused_expiring_items && dispatchPlan.paused_expiring_items.length > 0 ? (
            <p className="text-[11px] text-[#FBBF24]">
              Automatically skipped expiring/over-covered SKUs from this warehouse order:{" "}
              {dispatchPlan.paused_expiring_items.join(", ")}.
            </p>
          ) : null}
        </GlassCard>
      ) : null}

      {/* Add / Edit Stock Modal */}
      {stockModalOpen ? (
        <GlassCard className="space-y-4 border-[#5EEAD4]/35 p-5">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-[#F4F5F7]">
              {editingId ? `Edit Stock · ${formName}` : "Add New Product / Stock"}
            </h2>
            <button
              type="button"
              onClick={() => setStockModalOpen(false)}
              className="text-xs text-[#A0A6B4] hover:text-[#F4F5F7]"
            >
              Cancel
            </button>
          </div>
          <form onSubmit={handleSaveStock} className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <input
              required
              disabled={Boolean(editingId)}
              value={formPid}
              onChange={(e) => setFormPid(e.target.value)}
              placeholder="SKU ID (e.g. P051)"
              className="rounded-xl border border-white/15 bg-[#0B0D12] px-3 py-2 text-xs text-[#F4F5F7] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5EEAD4] disabled:opacity-50"
            />
            <input
              required
              value={formName}
              onChange={(e) => setFormName(e.target.value)}
              placeholder="Product name"
              className="rounded-xl border border-white/15 bg-[#0B0D12] px-3 py-2 text-xs text-[#F4F5F7] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5EEAD4]"
            />
            <input
              required
              value={formCat}
              onChange={(e) => setFormCat(e.target.value)}
              placeholder="Category"
              className="rounded-xl border border-white/15 bg-[#0B0D12] px-3 py-2 text-xs text-[#F4F5F7] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5EEAD4]"
            />
            <input
              type="number"
              value={formStock}
              onChange={(e) => setFormStock(e.target.value)}
              placeholder="Current stock"
              className="rounded-xl border border-white/15 bg-[#0B0D12] px-3 py-2 text-xs text-[#F4F5F7] tabular focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5EEAD4]"
            />
            <input
              type="number"
              value={formRol}
              onChange={(e) => setFormRol(e.target.value)}
              placeholder="Reorder level"
              className="rounded-xl border border-white/15 bg-[#0B0D12] px-3 py-2 text-xs text-[#F4F5F7] tabular focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5EEAD4]"
            />
            <input
              type="number"
              step="0.01"
              value={formCost}
              onChange={(e) => setFormCost(e.target.value)}
              placeholder="Unit cost (₹)"
              className="rounded-xl border border-white/15 bg-[#0B0D12] px-3 py-2 text-xs text-[#F4F5F7] tabular focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5EEAD4]"
            />
            <input
              type="number"
              min={1}
              value={formLt}
              onChange={(e) => setFormLt(e.target.value)}
              placeholder="Lead time days"
              className="rounded-xl border border-white/15 bg-[#0B0D12] px-3 py-2 text-xs text-[#F4F5F7] tabular focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5EEAD4]"
            />
            <input
              type="number"
              min={1}
              value={formPack}
              onChange={(e) => setFormPack(e.target.value)}
              placeholder="Pack size"
              className="rounded-xl border border-white/15 bg-[#0B0D12] px-3 py-2 text-xs text-[#F4F5F7] tabular focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5EEAD4]"
            />
            <div className="flex flex-col">
              <label className="mb-0.5 text-[10px] text-[#A0A6B4]">Batch Expiry Date (Optional)</label>
              <input
                type="date"
                value={formExpiry}
                onChange={(e) => setFormExpiry(e.target.value)}
                className="rounded-xl border border-white/15 bg-[#0B0D12] px-3 py-1.5 text-xs text-[#F4F5F7] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5EEAD4]"
              />
            </div>
            <div className="col-span-full flex justify-end gap-2">
              <button
                type="submit"
                disabled={savingStock}
                className="rounded-xl bg-[#5EEAD4] px-4 py-2 text-xs font-semibold text-[#0B0D12]"
              >
                {savingStock ? "Saving..." : editingId ? "Update Stock" : "Save Product"}
              </button>
            </div>
          </form>
        </GlassCard>
      ) : null}

      {/* Sales-Only Notice */}
      {data.stock_advice_disabled ? (
        <GlassCard className="flex items-start gap-3 border-[#5EEAD4]/35 bg-[#5EEAD4]/[0.08] p-4 text-xs text-[#F4F5F7]">
          <Info className="mt-0.5 h-4 w-4 shrink-0 text-[#5EEAD4]" />
          <div>
            <span className="font-semibold text-[#5EEAD4]">
              Sales-Only Mode Active
            </span>
            <p className="mt-0.5 text-[#A0A6B4]">
              Demand patterns and forecasts are shown below. Upload{" "}
              <code className="text-[#F4F5F7]">inventory.csv</code> to enable stockout alerts
              and reorder quantities.
            </p>
          </div>
        </GlassCard>
      ) : null}

      {/* Three Large KPI Numbers on Top */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        <GlassCard className="p-6">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium uppercase tracking-wider text-[#A0A6B4]">
              {t.marginRisk}
            </span>
            <span className="rounded-lg border border-[#F87171]/30 bg-[#F87171]/15 p-1.5 text-[#F87171]">
              <AlertTriangle className="h-4 w-4" />
            </span>
          </div>
          <p className="mt-3 text-3xl font-bold tracking-tight text-[#F4F5F7] tabular">
            {formatINR(kpis.margin_at_risk)}
          </p>
          <p className="mt-2 text-xs text-[#A0A6B4] tabular">
            <span className="font-medium text-[#F87171]">{kpis.critical_count} Critical</span>{" "}
            · {kpis.reorder_count} Reorder SKUs
          </p>
        </GlassCard>

        <GlassCard className="p-6">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium uppercase tracking-wider text-[#A0A6B4]">
              {t.slowCash}
            </span>
            <span className="rounded-lg border border-[#94A3B8]/30 bg-[#94A3B8]/15 p-1.5 text-[#94A3B8]">
              <PauseCircle className="h-4 w-4" />
            </span>
          </div>
          <p className="mt-3 text-3xl font-bold tracking-tight text-[#F4F5F7] tabular">
            {formatINR(kpis.cash_in_slow_dead)}
          </p>
          <p className="mt-2 text-xs text-[#A0A6B4] tabular">
            Tied up across {kpis.slow_dead_count} slow/dead items
          </p>
        </GlassCard>

        <GlassCard className="p-6">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium uppercase tracking-wider text-[#A0A6B4]">
              {t.orderSpend}
            </span>
            <span className="rounded-lg border border-[#5EEAD4]/35 bg-[#5EEAD4]/15 p-1.5 text-[#5EEAD4]">
              <TrendingDown className="h-4 w-4 rotate-180" />
            </span>
          </div>
          <p className="mt-3 text-3xl font-bold tracking-tight text-[#5EEAD4] tabular">
            {formatINR(kpis.recommended_order_spend)}
          </p>
          <p className="mt-2 text-xs text-[#A0A6B4] tabular">
            {kpis.total_products} total SKUs · {kpis.insufficient_data_count} declined (&lt;14d)
          </p>
        </GlassCard>
      </div>

      {/* Inline "Why?" Quick Inspector when row selected */}
      {selectedItem ? (
        <div className="space-y-2">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-[#A0A6B4]">
              Quick Calculation Breakdown · {selectedItem.product_name}
            </span>
            <div className="flex items-center gap-3">
              <button
                type="button"
                onClick={() => openEditModal(selectedItem)}
                className="inline-flex items-center gap-1 text-xs font-medium text-[#F4F5F7] hover:text-[#5EEAD4]"
              >
                <Edit3 className="h-3.5 w-3.5" /> Edit Stock
              </button>
              <button
                type="button"
                onClick={() => handleArchiveItem(selectedItem.product_id)}
                className="inline-flex items-center gap-1 text-xs font-medium text-[#F87171] hover:underline"
              >
                <Archive className="h-3.5 w-3.5" /> Archive
              </button>
              <button
                type="button"
                onClick={() => navigate(`/products/${selectedItem.product_id}`)}
                className="inline-flex items-center gap-1 text-xs font-medium text-[#5EEAD4] hover:underline"
              >
                Full Chart & Models <ArrowUpRight className="h-3.5 w-3.5" />
              </button>
              <button
                type="button"
                onClick={() => setSelectedItem(null)}
                className="text-xs text-[#A0A6B4] hover:text-[#F4F5F7]"
              >
                Close
              </button>
            </div>
          </div>
          <WhyPanel item={selectedItem} lang={lang} />
        </div>
      ) : null}

      {/* Filter Toolbar */}
      <div className="surface-solid overflow-hidden">
        <div className="flex flex-col justify-between gap-3 border-b border-white/10 p-4 lg:flex-row lg:items-center">
          <div className="flex flex-wrap items-center gap-1 rounded-xl bg-black/40 p-1 text-xs">
            {(
              [
                { id: "action_needed", label: `Action Needed (${kpis.critical_count + kpis.reorder_count})` },
                { id: "Critical", label: `Critical (${kpis.critical_count})` },
                { id: "Reorder", label: `Reorder (${kpis.reorder_count})` },
                { id: "slow_dead", label: `Slow & Dead (${kpis.slow_dead_count})` },
                { id: "alerts", label: "Data Alerts" },
                { id: "all", label: `All (${data.items.length})` },
              ] as { id: FilterTab; label: string }[]
            ).map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => setTab(item.id)}
                className={cn(
                  "rounded-lg px-3 py-1.5 font-medium transition-colors duration-150",
                  tab === item.id
                    ? "bg-[#5EEAD4] text-[#0B0D12]"
                    : "text-[#A0A6B4] hover:text-[#F4F5F7]"
                )}
              >
                {item.label}
              </button>
            ))}
          </div>

          <div className="relative w-full lg:w-72">
            <Search className="pointer-events-none absolute top-1/2 left-3 h-3.5 w-3.5 -translate-y-1/2 text-[#A0A6B4]" />
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search SKU, product, category..."
              className="w-full rounded-xl border border-white/15 bg-[#0B0D12] py-2 pr-3 pl-9 text-xs text-[#F4F5F7] placeholder:text-[#A0A6B4]/60 focus:border-[#5EEAD4] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5EEAD4]"
            />
          </div>
        </div>

        {/* Simple Visual Cards Mode (Built for low-literacy / mobile shopkeepers) */}
        {simpleMode ? (
          <div className="grid grid-cols-1 gap-3 p-4 md:grid-cols-2">
            {filteredItems.length === 0 ? (
              <p className="col-span-full py-8 text-center text-sm text-[#A0A6B4]">
                No products match this filter.
              </p>
            ) : (
              filteredItems.map((item) => {
                const boxes =
                  item.recommended_order_qty > 0
                    ? Math.max(1, Math.ceil(item.recommended_order_qty / Math.max(1, item.pack_size)))
                    : 0;
                return (
                  <GlassCard
                    key={item.product_id}
                    onClick={() => setSelectedItem(item)}
                    className="cursor-pointer space-y-3 p-4 hover:border-white/25"
                  >
                    <div className="flex items-start justify-between gap-3">
                      <div>
                        <h3 className="text-base font-semibold text-[#F4F5F7]">
                          {item.product_name}
                        </h3>
                        <p className="text-xs text-[#A0A6B4]">
                          {t.statusSimple[item.status] ?? item.status}
                        </p>
                      </div>
                      <StatusBadge status={item.status} />
                    </div>

                    <StockGauge
                      daysOfCover={item.days_of_cover}
                      leadTimeDays={item.lead_time_days}
                      status={item.status}
                    />

                    <p className="text-xs leading-relaxed text-[#F4F5F7]">
                      {item.explanation_text}
                    </p>

                    <div className="flex flex-wrap items-center justify-between gap-2 border-t border-white/10 pt-3">
                      <div className="flex items-center gap-2 text-xs tabular">
                        <Box className="h-4 w-4 text-[#5EEAD4]" />
                        {boxes > 0 ? (
                          <span className="font-semibold text-[#5EEAD4]">
                            {t.orderNow} {boxes} {t.boxes} ({item.recommended_order_qty} pcs) ·{" "}
                            {formatINR(item.order_cost)}
                          </span>
                        ) : (
                          <span className="text-[#A0A6B4]">
                            {item.forecast_allowed ? "No order needed" : "Need ≥14d history"}
                          </span>
                        )}
                      </div>
                      <SpeakButton text={item.explanation_text} lang={lang} />
                    </div>
                  </GlassCard>
                );
              })
            )}
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-white/10 bg-[#171C2B] text-[11px] uppercase tracking-wider text-[#A0A6B4]">
                <tr>
                  <th className="px-4 py-3">Product</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Confidence</th>
                  <th className="px-4 py-3 text-right">Stock / Cover</th>
                  <th className="px-4 py-3 text-right">Demand (d ± σ)</th>
                  <th className="px-4 py-3 text-right">Order Qty</th>
                  <th className="px-4 py-3 text-right">Order Cost</th>
                  <th className="px-4 py-3 text-right">Risk / Tied Cash</th>
                  <th className="px-4 py-3 text-right">Why?</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/[0.06]">
                {filteredItems.length === 0 ? (
                  <tr>
                    <td colSpan={9} className="px-4 py-10 text-center text-sm text-[#A0A6B4]">
                      No products match this filter.
                    </td>
                  </tr>
                ) : (
                  filteredItems.map((item) => {
                    const riskOrCash =
                      item.status === "Slow" || item.status === "Dead"
                        ? item.cash_tied_up
                        : item.margin_at_risk;
                    const boxes =
                      item.recommended_order_qty > 0
                        ? Math.max(1, Math.ceil(item.recommended_order_qty / Math.max(1, item.pack_size)))
                        : 0;
                    return (
                      <tr
                        key={item.product_id}
                        onClick={() => setSelectedItem(item)}
                        className={cn(
                          "cursor-pointer transition-colors duration-150 hover:bg-white/[0.04]",
                          selectedItem?.product_id === item.product_id && "bg-[#5EEAD4]/[0.06]"
                        )}
                      >
                        <td className="px-4 py-3">
                          <div className="flex flex-col">
                            <span className="font-medium text-[#F4F5F7]">
                              {item.product_name}
                            </span>
                            <span className="mt-0.5 text-[11px] text-[#A0A6B4]">
                              {item.product_id} · {item.category}
                              {item.has_stockout_flag ? " · Stockout Run" : ""}
                              {item.has_anomaly ? " · Spike Flagged" : ""}
                              {item.lead_time_assumed ? " · L=7d assumed" : ""}
                            </span>
                          </div>
                        </td>
                        <td className="px-4 py-3">
                          <StatusBadge status={item.status} />
                        </td>
                        <td className="px-4 py-3">
                          <ConfidenceBadge confidence={item.confidence} />
                        </td>
                        <td className="w-32 px-4 py-3 text-right tabular">
                          <span className="block font-medium text-[#F4F5F7]">
                            {item.current_stock !== null ? formatNumber(item.current_stock, 0) : "—"}
                          </span>
                          <span className="mb-1 block text-[11px] text-[#A0A6B4]">
                            {item.days_of_cover === null
                              ? "—"
                              : item.days_of_cover >= 900
                                ? "No recent sales"
                                : `${formatNumber(item.days_of_cover, 1)}d cover`}
                          </span>
                          <StockGauge
                            daysOfCover={item.days_of_cover}
                            leadTimeDays={item.lead_time_days}
                            status={item.status}
                          />
                        </td>
                        <td className="px-4 py-3 text-right tabular">
                          {item.daily_demand !== null ? (
                            <>
                              <span className="block font-medium text-[#F4F5F7]">
                                {formatNumber(item.daily_demand, 2)}/d
                              </span>
                              <span className="text-[11px] text-[#A0A6B4]">
                                ±{formatNumber(item.daily_error, 2)} · {item.winning_model}
                              </span>
                            </>
                          ) : (
                            <span className="text-[#A0A6B4]">Not enough data</span>
                          )}
                        </td>
                        <td className="px-4 py-3 text-right tabular">
                          {item.recommended_order_qty > 0 ? (
                            <>
                              <span className="block font-semibold text-[#5EEAD4]">
                                {formatNumber(item.recommended_order_qty, 0)} ({boxes} {t.boxes})
                              </span>
                              <span className="text-[11px] text-[#A0A6B4]">
                                pack ×{item.pack_size}
                                {item.order_by_date ? ` · by ${item.order_by_date}` : ""}
                              </span>
                            </>
                          ) : (
                            <span className="text-[#A0A6B4]">0</span>
                          )}
                        </td>
                        <td className="px-4 py-3 text-right font-medium text-[#F4F5F7] tabular">
                          {item.order_cost > 0 ? formatINR(item.order_cost) : "—"}
                        </td>
                        <td className="px-4 py-3 text-right tabular">
                          <span
                            className={cn(
                              "font-medium",
                              item.status === "Critical"
                                ? "text-[#F87171]"
                                : item.status === "Reorder"
                                  ? "text-[#FBBF24]"
                                  : "text-[#A0A6B4]"
                            )}
                          >
                            {riskOrCash > 0 ? formatINR(riskOrCash) : "—"}
                          </span>
                        </td>
                        <td className="px-4 py-3 text-right">
                          <div className="inline-flex items-center gap-1.5">
                            <SpeakButton text={item.explanation_text} lang={lang} label="" />
                            <Link
                              to={`/products/${item.product_id}`}
                              onClick={(e) => e.stopPropagation()}
                              className="inline-flex items-center gap-1 rounded-lg border border-white/15 bg-white/[0.05] px-2.5 py-1 text-[11px] font-medium text-[#5EEAD4] transition-colors duration-150 hover:bg-[#5EEAD4]/15"
                            >
                              Inspect
                              <ArrowUpRight className="h-3 w-3" />
                            </Link>
                          </div>
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
