import React from "react";
import { Link } from "react-router-dom";
import {
  AlertTriangle,
  ArrowDownRight,
  ArrowUpRight,
  Clock,
  Info,
  Scale,
  ShieldAlert,
  TrendingDown,
  TrendingUp,
} from "lucide-react";
import { api } from "@/api/client";
import { GlassCard } from "@/components/ui/GlassCard";
import { SpeakButton } from "@/components/ui/SpeakButton";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/StateViews";
import { useAutoSync } from "@/hooks/useAutoSync";
import type { AppLang } from "@/lib/i18n";
import { cn, formatINR, formatNumber } from "@/lib/utils";
import type { PriceWatchItem, PriceWatchResponse } from "@/types";

export function PriceWatchPage({ lang = "en" }: { lang?: AppLang }) {
  const [data, setData] = React.useState<PriceWatchResponse | null>(null);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);
  const [editingPid, setEditingPid] = React.useState<string | null>(null);
  const [costInput, setCostInput] = React.useState("");
  const [mrpInput, setMrpInput] = React.useState("");
  const [saving, setSaving] = React.useState(false);

  const loadData = React.useCallback(async () => {
    setError(null);
    try {
      const res = await api.getPriceWatch();
      setData(res);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to load price watch";
      if (msg.includes("404") || msg.toLowerCase().includes("no dataset")) {
        setData(null);
      } else {
        setError(msg);
      }
    } finally {
      setLoading(false);
    }
  }, []);

  React.useEffect(() => {
    loadData();
  }, [loadData]);

  useAutoSync(loadData);

  const openEditor = (item: PriceWatchItem) => {
    setEditingPid(item.product_id);
    setCostInput(String(item.unit_cost));
    setMrpInput(item.mrp !== null ? String(item.mrp) : "");
  };

  const handleSaveCostMrp = async (e: React.FormEvent, pid: string) => {
    e.preventDefault();
    setSaving(true);
    try {
      await api.patchStock(pid, {
        unit_cost: costInput ? Number(costInput) : undefined,
        mrp: mrpInput ? Number(mrpInput) : undefined,
      });
      setEditingPid(null);
      await loadData();
    } finally {
      setSaving(false);
    }
  };

  if (loading) return <LoadingState message="Checking supplier costs, MRP caps & inflation snapshot..." />;
  if (error) return <ErrorState message={error} onRetry={loadData} />;
  if (!data) {
    return (
      <EmptyState
        title="No Shop Data Loaded Yet"
        description="Upload sales & inventory CSVs or load the Sample Grocery Dataset on Upload & Health to unlock Price Watch, Margin Guard & Expiry alerts."
        icon={<Scale className="h-6 w-6" />}
      />
    );
  }

  const spoken =
    lang === "hi"
      ? `${data.summary.margin_squeezed_count} सामान पर मुनाफा कम होने का अलर्ट और ${data.summary.expiry_risk_count} सामान पर एक्सपायरी खतरा है। ${data.summary.buy_early_count} सामान की कीमत बढ़ रही है।`
      : lang === "or"
        ? `${data.summary.margin_squeezed_count}ଟି ଜିନିଷରେ ମାର୍ଜିନ କମିବାର ସତର୍କତା ଏବଂ ${data.summary.expiry_risk_count}ଟିରେ ଏକ୍ସପାୟାରୀ ବିପଦ ଅଛି।`
        : `${data.summary.margin_squeezed_count} items have margin guard alerts and ${data.summary.expiry_risk_count} face shelf-life expiry risk. ${data.summary.buy_early_count} commodities show a rising price trend.`;

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-end">
        <div>
          <p className="text-xs font-medium uppercase tracking-widest text-[#5EEAD4]">
            Price Watch · Margin Guard · Expiry Check (Auto-Updated)
          </p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-[#F4F5F7]">
            Indian Market Prices, Margin Guard &amp; Shelf Life
          </h1>
          <p className="mt-1 text-xs text-[#A0A6B4]">
            Saved snapshot as of <strong className="text-[#F4F5F7]">{data.as_of_date}</strong> · {data.source}
          </p>
        </div>
        <SpeakButton text={spoken} lang={lang} />
      </div>

      {/* Mandatory Disclaimers & Macro CPI Headline */}
      <GlassCard className="space-y-3 border-[#FBBF24]/30 bg-[#FBBF24]/[0.04] p-5">
        <div className="flex flex-col justify-between gap-2 sm:flex-row sm:items-center">
          <div className="flex items-center gap-2 text-sm font-semibold text-[#F4F5F7]">
            <TrendingUp className="h-4 w-4 text-[#FBBF24]" />
            <span>{data.headline}</span>
          </div>
          <div className="flex flex-wrap gap-2 text-[11px] tabular">
            <span className="rounded-full border border-white/15 bg-white/[0.06] px-2.5 py-0.5 text-[#F4F5F7]">
              Retail CPI: +{data.macro.retail_cpi_yoy_pct}%
            </span>
            <span className="rounded-full border border-[#F87171]/35 bg-[#F87171]/15 px-2.5 py-0.5 text-[#F87171]">
              Food Inflation: +{data.macro.food_cpi_yoy_pct}%
            </span>
          </div>
        </div>

        {/* All-India Dated Commodity Snapshot Strip */}
        <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4 lg:grid-cols-7">
          {data.commodities.map((c) => (
            <div
              key={c.id}
              className="rounded-xl border border-white/10 bg-[#0B0D12]/80 px-3 py-2 text-xs tabular"
            >
              <span className="block truncate text-[11px] text-[#A0A6B4]">{c.label}</span>
              <span className="mt-0.5 block font-semibold text-[#F4F5F7]">
                {c.avg_retail_price_per_kg !== null
                  ? `₹${formatNumber(c.avg_retail_price_per_kg, 2)}/${c.unit_label.replace("per ", "")}`
                  : "Index only"}
              </span>
              <span
                className={cn(
                  "mt-0.5 inline-flex items-center gap-0.5 text-[11px] font-medium",
                  c.yoy_change_pct > 0 ? "text-[#F87171]" : "text-[#34D399]"
                )}
              >
                {c.yoy_change_pct > 0 ? (
                  <ArrowUpRight className="h-3 w-3" />
                ) : (
                  <ArrowDownRight className="h-3 w-3" />
                )}
                {c.yoy_change_pct > 0 ? "+" : ""}
                {c.yoy_change_pct}% YoY
              </span>
            </div>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-x-5 gap-y-1 text-[11px] text-[#A0A6B4]">
          <span className="inline-flex items-center gap-1.5 text-[#FBBF24]">
            <Info className="h-3.5 w-3.5" />
            <strong>Important:</strong> {data.disclaimers.join(" · ")}
          </span>
        </div>
      </GlassCard>

      {/* Summary Cards */}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
        <GlassCard className="p-4">
          <span className="text-xs text-[#A0A6B4]">Supplier Cost Rises</span>
          <p className="mt-1 text-2xl font-bold text-[#FBBF24] tabular">{data.summary.cost_spikes_count}</p>
        </GlassCard>
        <GlassCard className="p-4">
          <span className="text-xs text-[#A0A6B4]">Margin Guard Alerts</span>
          <p className="mt-1 text-2xl font-bold text-[#F87171] tabular">{data.summary.margin_squeezed_count}</p>
        </GlassCard>
        <GlassCard className="p-4">
          <span className="text-xs text-[#A0A6B4]">Buy Slightly Earlier</span>
          <p className="mt-1 text-2xl font-bold text-[#5EEAD4] tabular">{data.summary.buy_early_count}</p>
        </GlassCard>
        <GlassCard className="p-4">
          <span className="text-xs text-[#A0A6B4]">Buy Smaller Lots</span>
          <p className="mt-1 text-2xl font-bold text-[#34D399] tabular">{data.summary.small_lots_count}</p>
        </GlassCard>
        <GlassCard className="p-4">
          <span className="text-xs text-[#A0A6B4]">Expiry / Shelf-Life Risk</span>
          <p className="mt-1 text-2xl font-bold text-[#F87171] tabular">{data.summary.expiry_risk_count}</p>
        </GlassCard>
      </div>

      {/* Early Expiry & Shelf Life Warning Strip */}
      {data.expiry_alerts.length > 0 ? (
        <GlassCard className="space-y-3 border-[#F87171]/35 bg-[#F87171]/[0.05] p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-sm font-semibold text-[#F87171]">
              <Clock className="h-4 w-4" />
              Early Expiry &amp; Overstock Risk ({data.expiry_alerts.length} SKUs)
            </div>
            <Link to="/slow-stock" className="text-xs font-semibold text-[#5EEAD4] hover:underline">
              Open Stock Rescue Clearance →
            </Link>
          </div>
          <div className="grid grid-cols-1 gap-2.5 md:grid-cols-2">
            {data.expiry_alerts.slice(0, 6).map((ea) => (
              <div
                key={ea.product_id}
                className="flex items-start justify-between gap-3 rounded-xl border border-white/10 bg-[#121621] p-3 text-xs"
              >
                <div>
                  <Link to={`/products/${ea.product_id}`} className="font-semibold text-[#F4F5F7] hover:text-[#5EEAD4]">
                    {ea.product_name}
                  </Link>
                  <p className="mt-0.5 text-[#A0A6B4]">{ea.action_hint}</p>
                </div>
                <span className="shrink-0 rounded-md bg-[#F87171]/15 px-2 py-0.5 font-semibold text-[#F87171] tabular">
                  {ea.days_to_expiry !== null
                    ? ea.days_to_expiry <= 0
                      ? "Expired"
                      : `${ea.days_to_expiry}d left`
                    : ea.days_of_cover >= 900
                      ? `No recent sales / ${ea.shelf_life_days}d`
                      : `${ea.days_of_cover}d / ${ea.shelf_life_days}d`}
                </span>
              </div>
            ))}
          </div>
        </GlassCard>
      ) : null}

      {/* Price Watch & Margin Guard Table */}
      <div className="surface-solid overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-white/10 bg-[#171C2B] text-[11px] uppercase text-[#A0A6B4]">
            <tr>
              <th className="px-4 py-3">Product &amp; Market Benchmark</th>
              <th className="px-4 py-3 text-right">Supplier Cost</th>
              <th className="px-4 py-3 text-right">Sell / MRP</th>
              <th className="px-4 py-3 text-right">Margin</th>
              <th className="px-4 py-3">Margin Guard (Never &gt; MRP)</th>
              <th className="px-4 py-3">Buy More / Less Hint</th>
              <th className="px-4 py-3 text-right">Bill / MRP</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-white/[0.06]">
            {data.items.map((item) => (
              <React.Fragment key={item.product_id}>
                <tr className="hover:bg-white/[0.03]">
                  <td className="px-4 py-3">
                    <Link to={`/products/${item.product_id}`} className="font-semibold text-[#F4F5F7] hover:text-[#5EEAD4]">
                      {item.product_name}
                    </Link>
                    <div className="mt-0.5 flex flex-wrap items-center gap-1.5 text-[11px] text-[#A0A6B4]">
                      <span>{item.category}</span>
                      {item.matched_commodity ? (
                        <span className="rounded bg-white/[0.08] px-1.5 py-0.5 text-[#5EEAD4]">
                          {item.matched_commodity}{" "}
                          {item.market_yoy_pct !== null
                            ? `(${item.market_yoy_pct > 0 ? "+" : ""}${item.market_yoy_pct}% YoY)`
                            : ""}
                        </span>
                      ) : null}
                    </div>
                  </td>
                  <td className="px-4 py-3 text-right tabular">
                    <span className="block font-semibold text-[#F4F5F7]">
                      {formatINR(item.unit_cost)}
                    </span>
                    {item.prev_unit_cost !== null ? (
                      <span
                        className={cn(
                          "text-[11px]",
                          item.cost_change_pct > 0 ? "text-[#F87171]" : "text-[#34D399]"
                        )}
                      >
                        was {formatINR(item.prev_unit_cost)} ({item.cost_change_pct > 0 ? "+" : ""}
                        {item.cost_change_pct}%)
                      </span>
                    ) : null}
                  </td>
                  <td className="px-4 py-3 text-right tabular">
                    <span className="block text-[#F4F5F7]">{formatINR(item.selling_price)}</span>
                    <span className="text-[11px] text-[#A0A6B4]">
                      {item.mrp !== null ? `MRP ${formatINR(item.mrp)}` : "MRP unset"}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-right tabular">
                    <span
                      className={cn(
                        "block font-semibold",
                        item.current_margin_rs <= 0
                          ? "text-[#F87171]"
                          : item.current_margin_pct < 10
                            ? "text-[#FBBF24]"
                            : "text-[#34D399]"
                      )}
                    >
                      {formatINR(item.current_margin_rs)}
                    </span>
                    <span className="text-[11px] text-[#A0A6B4]">{item.current_margin_pct}%</span>
                  </td>
                  <td className="max-w-xs px-4 py-3">
                    {item.suggested_selling_price !== null ? (
                      <div className="mb-1 flex items-center gap-1.5">
                        <ShieldAlert
                          className={cn(
                            "h-3.5 w-3.5 shrink-0",
                            item.guard_status === "loss" ? "text-[#F87171]" : "text-[#FBBF24]"
                          )}
                        />
                        <span className="font-semibold text-[#5EEAD4] tabular">
                          Suggested: {formatINR(item.suggested_selling_price)}
                        </span>
                      </div>
                    ) : null}
                    <p className="text-[11px] text-[#A0A6B4]">{item.guard_note}</p>
                  </td>
                  <td className="max-w-xs px-4 py-3">
                    <span
                      className={cn(
                        "mb-1 inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[10px] font-semibold",
                        item.buy_signal === "buy_early"
                          ? "border-[#FBBF24]/40 bg-[#FBBF24]/15 text-[#FBBF24]"
                          : item.buy_signal === "small_lots"
                            ? "border-[#34D399]/40 bg-[#34D399]/15 text-[#34D399]"
                            : item.buy_signal === "expiry_watch"
                              ? "border-[#F87171]/40 bg-[#F87171]/15 text-[#F87171]"
                              : "border-white/15 bg-white/[0.05] text-[#A0A6B4]"
                      )}
                    >
                      {item.buy_signal === "buy_early" ? (
                        <TrendingUp className="h-3 w-3" />
                      ) : item.buy_signal === "small_lots" ? (
                        <TrendingDown className="h-3 w-3" />
                      ) : item.buy_signal === "expiry_watch" ? (
                        <AlertTriangle className="h-3 w-3" />
                      ) : null}
                      {item.buy_signal === "buy_early"
                        ? "Buy Slightly Earlier"
                        : item.buy_signal === "small_lots"
                          ? "Buy Smaller Lots"
                          : item.buy_signal === "expiry_watch"
                            ? "Expiry Risk"
                            : "Normal"}
                    </span>
                    <p className="text-[11px] text-[#A0A6B4]">{item.buy_hint}</p>
                  </td>
                  <td className="px-4 py-3 text-right">
                    <button
                      type="button"
                      onClick={() => openEditor(item)}
                      className="rounded-lg border border-white/15 bg-white/[0.06] px-2.5 py-1 text-[11px] font-medium text-[#5EEAD4] hover:bg-[#5EEAD4]/15"
                    >
                      Update Cost/MRP
                    </button>
                  </td>
                </tr>
                {editingPid === item.product_id ? (
                  <tr className="bg-[#0B0D12]">
                    <td colSpan={7} className="px-4 py-3">
                      <form
                        onSubmit={(e) => handleSaveCostMrp(e, item.product_id)}
                        className="flex flex-wrap items-center gap-3 text-xs"
                      >
                        <span className="font-medium text-[#F4F5F7]">
                          Log Supplier Bill for {item.product_name}:
                        </span>
                        <label className="flex items-center gap-1.5 text-[#A0A6B4]">
                          New Cost (₹)
                          <input
                            type="number"
                            step="0.01"
                            min={0}
                            value={costInput}
                            onChange={(e) => setCostInput(e.target.value)}
                            className="w-24 rounded-lg border border-white/15 bg-[#121621] px-2.5 py-1 text-[#F4F5F7] tabular focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5EEAD4]"
                          />
                        </label>
                        <label className="flex items-center gap-1.5 text-[#A0A6B4]">
                          Printed MRP Ceiling (₹)
                          <input
                            type="number"
                            step="0.01"
                            min={0}
                            value={mrpInput}
                            onChange={(e) => setMrpInput(e.target.value)}
                            placeholder="Optional"
                            className="w-24 rounded-lg border border-white/15 bg-[#121621] px-2.5 py-1 text-[#F4F5F7] tabular focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5EEAD4]"
                          />
                        </label>
                        <button
                          type="submit"
                          disabled={saving}
                          className="rounded-lg bg-[#5EEAD4] px-3 py-1 font-semibold text-[#0B0D12]"
                        >
                          {saving ? "Recalculating..." : "Save & Recalculate Margin Guard"}
                        </button>
                        <button
                          type="button"
                          onClick={() => setEditingPid(null)}
                          className="text-[#A0A6B4] hover:text-[#F4F5F7]"
                        >
                          Cancel
                        </button>
                      </form>
                    </td>
                  </tr>
                ) : null}
              </React.Fragment>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
