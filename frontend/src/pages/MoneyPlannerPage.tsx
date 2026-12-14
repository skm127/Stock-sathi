import React from "react";
import { Link } from "react-router-dom";
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Download,
  MessageSquareShare,
  Sliders,
  Wallet,
  Zap,
} from "lucide-react";
import { api } from "@/api/client";
import { GlassCard } from "@/components/ui/GlassCard";
import { SpeakButton } from "@/components/ui/SpeakButton";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/StateViews";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { UI_LABELS, type AppLang } from "@/lib/i18n";
import { cn, formatINR, formatNumber } from "@/lib/utils";
import type { PlanResponse } from "@/types";

export function MoneyPlannerPage({ lang = "en" }: { lang?: AppLang }) {
  const [budget, setBudget] = React.useState(25000);
  const [subtractDues, setSubtractDues] = React.useState(false);
  const [shockOpen, setShockOpen] = React.useState(false);
  const [demandUpliftPct, setDemandUpliftPct] = React.useState(0);
  const [extraLeadDays, setExtraLeadDays] = React.useState(0);

  const [plan, setPlan] = React.useState<PlanResponse | null>(null);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);
  const [waPreviewOpen, setWaPreviewOpen] = React.useState(false);
  const [botSentNotice, setBotSentNotice] = React.useState<string | null>(null);
  const [sendingBot, setSendingBot] = React.useState(false);

  const fetchPlan = React.useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.runPlan({
        budget,
        subtract_dues: subtractDues,
        demand_uplift_pct: demandUpliftPct,
        extra_lead_days: extraLeadDays,
      });
      setPlan(res);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Planner unavailable";
      setError(msg);
      setPlan(null);
    } finally {
      setLoading(false);
    }
  }, [budget, subtractDues, demandUpliftPct, extraLeadDays]);

  React.useEffect(() => {
    const t = setTimeout(() => {
      fetchPlan();
    }, 120);
    return () => clearTimeout(t);
  }, [fetchPlan]);

  const exportCsv = () => {
    if (!plan) return;
    const rows = [
      ["product_id", "product_name", "status", "order_qty", "pack_size", "unit_cost", "total_cost", "margin_protected"],
      ...plan.buy_now.map((r) => [
        r.product_id,
        `"${r.product_name.replace(/"/g, '""')}"`,
        r.status,
        String(r.recommended_order_qty),
        String(r.pack_size),
        String(r.unit_cost),
        String(r.total_cost),
        String(r.margin_protected),
      ]),
    ];
    const blob = new Blob([rows.map((r) => r.join(",")).join("\n")], { type: "text/csv" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `stocksaathi_purchase_plan_${budget}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const whatsappText = plan
    ? [
        `StockSaathi Purchase Order (Budget ${formatINR(plan.effective_budget)}):`,
        ...plan.buy_now.map(
          (i, idx) =>
            `${idx + 1}. ${i.product_name} (${i.product_id}): ${i.recommended_order_qty} units (${i.packs_ordered} packs) — ${formatINR(i.total_cost)}`
        ),
        `Total Order Value: ${formatINR(plan.spent)}`,
      ].join("\n")
    : "";

  const waHref = `https://wa.me/?text=${encodeURIComponent(whatsappText)}`;

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <p className="text-xs font-medium uppercase tracking-widest text-[#5EEAD4]">
            Signature Feature · Capital Allocation
          </p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-[#F4F5F7]">
            Money Planner
          </h1>
          <p className="mt-1 text-sm text-[#A0A6B4]">
            Enter this week&apos;s cash budget. StockSaathi packs are ranked by margin
            protected per rupee spent so every rupee works hardest.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {plan ? (
            <SpeakButton
              lang={lang}
              text={
                lang === "hi"
                  ? `${Math.round(plan.effective_budget)} रुपये के बजट में आज ${plan.buy_now.length} सामान खरीदें (${Math.round(plan.spent)} रुपये खर्च), जिससे ${Math.round(plan.total_margin_protected)} रुपये का मुनाफ़ा बचेगा।`
                  : lang === "or"
                    ? `${Math.round(plan.effective_budget)} ଟଙ୍କା ବଜେଟରେ ଆଜି ${plan.buy_now.length}ଟି ଜିନିଷ କିଣନ୍ତୁ (${Math.round(plan.spent)} ଟଙ୍କା), ${Math.round(plan.total_margin_protected)} ଟଙ୍କା ଲାଭ ସୁରକ୍ଷିତ ହେବ।`
                    : `With ${Math.round(plan.effective_budget)} rupees, buy ${plan.buy_now.length} items now for ${Math.round(plan.spent)} rupees, protecting ${Math.round(plan.total_margin_protected)} rupees in profit.`
              }
            />
          ) : null}
          <button
            type="button"
            onClick={() => setShockOpen((v) => !v)}
            className={cn(
              "inline-flex items-center gap-1.5 rounded-xl border px-3.5 py-2 text-xs font-medium transition-colors duration-150",
              shockOpen || demandUpliftPct > 0 || extraLeadDays > 0
                ? "border-[#FBBF24]/50 bg-[#FBBF24]/15 text-[#FBBF24]"
                : "border-white/15 bg-white/[0.05] text-[#F4F5F7] hover:bg-white/[0.1]"
            )}
          >
            <Zap className="h-3.5 w-3.5" />
            Shock Test
          </button>

          {plan && plan.buy_now.length > 0 ? (
            <>
              <button
                type="button"
                onClick={exportCsv}
                className="inline-flex items-center gap-1.5 rounded-xl border border-white/15 bg-white/[0.05] px-3.5 py-2 text-xs font-medium text-[#F4F5F7] transition-colors duration-150 hover:bg-white/[0.1]"
              >
                <Download className="h-3.5 w-3.5" />
                Export CSV
              </button>
              <button
                type="button"
                onClick={() => setWaPreviewOpen((v) => !v)}
                className="inline-flex items-center gap-1.5 rounded-xl bg-[#5EEAD4] px-4 py-2 text-xs font-semibold text-[#0B0D12] transition-opacity duration-150 hover:opacity-90"
              >
                <MessageSquareShare className="h-3.5 w-3.5" />
                WhatsApp Draft
              </button>
            </>
          ) : null}
        </div>
      </div>

      {/* Budget Controls */}
      <GlassCard className="space-y-4 p-6">
        <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-[#5EEAD4]/35 bg-[#5EEAD4]/15 text-[#5EEAD4]">
              <Wallet className="h-5 w-5" />
            </div>
            <div>
              <label htmlFor="budget-input" className="text-sm font-semibold text-[#F4F5F7]">
                Weekly Purchase Budget (₹)
              </label>
              <p className="text-xs text-[#A0A6B4]">
                Move slider or type an exact rupee cap. Total spend never exceeds budget.
              </p>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <input
              id="budget-input"
              type="number"
              min={0}
              max={500000}
              step={1000}
              value={budget}
              onChange={(e) => setBudget(Math.max(0, Number(e.target.value) || 0))}
              className="w-36 rounded-xl border border-white/15 bg-[#0B0D12] px-3 py-2 text-right text-base font-semibold text-[#5EEAD4] tabular focus:border-[#5EEAD4] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5EEAD4]"
            />
          </div>
        </div>

        <input
          type="range"
          min={2000}
          max={150000}
          step={1000}
          value={Math.min(150000, budget)}
          onChange={(e) => setBudget(Number(e.target.value))}
          aria-label="Weekly purchase budget slider"
          className="mint-slider w-full"
        />

        <div className="flex flex-wrap items-center justify-between gap-3 text-xs text-[#A0A6B4]">
          <div className="flex flex-wrap gap-2">
            {[10000, 25000, 50000, 75000, 100000].map((preset) => (
              <button
                key={preset}
                type="button"
                onClick={() => setBudget(preset)}
                className={cn(
                  "rounded-lg border px-2.5 py-1 tabular transition-colors duration-150",
                  budget === preset
                    ? "border-[#5EEAD4]/40 bg-[#5EEAD4]/15 text-[#5EEAD4]"
                    : "border-white/10 bg-white/[0.04] hover:text-[#F4F5F7]"
                )}
              >
                {formatINR(preset)}
              </button>
            ))}
          </div>

          <label className="inline-flex cursor-pointer items-center gap-2 text-xs text-[#A0A6B4]">
            <input
              type="checkbox"
              checked={subtractDues}
              onChange={(e) => setSubtractDues(e.target.checked)}
              className="accent-[#5EEAD4]"
            />
            Subtract supplier dues due this week
          </label>
        </div>

        {/* Shock Test Drawer */}
        {shockOpen ? (
          <div className="space-y-3 rounded-2xl border border-[#FBBF24]/30 bg-[#FBBF24]/[0.06] p-4">
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
              <span className="font-medium text-[#FBBF24]">
                Quick What-If Scenarios
              </span>
              <div className="flex flex-wrap gap-1.5">
                <button
                  type="button"
                  onClick={() => {
                    setDemandUpliftPct(50);
                    setExtraLeadDays(0);
                  }}
                  className="rounded-lg border border-[#FBBF24]/35 bg-[#FBBF24]/10 px-2.5 py-1 text-[#FBBF24] hover:bg-[#FBBF24]/20"
                >
                  Demand +50%
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setDemandUpliftPct(0);
                    setExtraLeadDays(3);
                  }}
                  className="rounded-lg border border-[#FBBF24]/35 bg-[#FBBF24]/10 px-2.5 py-1 text-[#FBBF24] hover:bg-[#FBBF24]/20"
                >
                  Supplier 3d late
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setDemandUpliftPct(0);
                    setExtraLeadDays(0);
                  }}
                  className="rounded-lg border border-white/15 bg-white/[0.04] px-2.5 py-1 text-[#A0A6B4] hover:text-[#F4F5F7]"
                >
                  Reset
                </button>
              </div>
            </div>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <div className="mb-1.5 flex items-center justify-between text-xs">
                <span className="flex items-center gap-1.5 font-medium text-[#FBBF24]">
                  <Sliders className="h-3.5 w-3.5" /> Demand Surge Shock
                </span>
                <span className="font-semibold text-[#F4F5F7] tabular">+{demandUpliftPct}%</span>
              </div>
              <input
                type="range"
                min={0}
                max={100}
                step={10}
                value={demandUpliftPct}
                onChange={(e) => setDemandUpliftPct(Number(e.target.value))}
                className="mint-slider w-full"
              />
            </div>

            <div>
              <div className="mb-1.5 flex items-center justify-between text-xs">
                <span className="flex items-center gap-1.5 font-medium text-[#FBBF24]">
                  <Clock className="h-3.5 w-3.5" /> Supplier Delay Shock
                </span>
                <span className="font-semibold text-[#F4F5F7] tabular">+{extraLeadDays} days</span>
              </div>
              <input
                type="range"
                min={0}
                max={10}
                step={1}
                value={extraLeadDays}
                onChange={(e) => setExtraLeadDays(Number(e.target.value))}
                className="mint-slider w-full"
              />
            </div>
            </div>
          </div>
        ) : null}
      </GlassCard>

      {/* WhatsApp Draft Preview (Owner must press send) */}
      {waPreviewOpen && plan ? (
        <GlassCard className="space-y-3 border-[#5EEAD4]/35 p-5">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-[#F4F5F7]">
              WhatsApp Order Preview (Owner Review Required)
            </h3>
            <button
              type="button"
              onClick={() => setWaPreviewOpen(false)}
              className="text-xs text-[#A0A6B4] hover:text-[#F4F5F7]"
            >
              Close
            </button>
          </div>
          <pre className="max-h-48 overflow-auto rounded-xl border border-white/10 bg-[#0B0D12] p-3 text-xs whitespace-pre-wrap text-[#F4F5F7]">
            {whatsappText}
          </pre>
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-[#A0A6B4]">
            <span>StockSaathi never sends messages automatically.</span>
            <div className="flex flex-wrap items-center gap-2">
              {botSentNotice ? (
                <Link to="/whatsapp-bot" className="text-[#34D399] hover:underline">
                  {botSentNotice} View Thread →
                </Link>
              ) : null}
              <button
                type="button"
                disabled={sendingBot}
                onClick={async () => {
                  setSendingBot(true);
                  setBotSentNotice(null);
                  try {
                    await api.sendWhatsAppDispatch({ budget_cap: plan.effective_budget });
                    setBotSentNotice("Dispatched via WhatsApp Bot.");
                  } catch (err) {
                    setBotSentNotice(err instanceof Error ? err.message : "Configure phone in Store Setup.");
                  } finally {
                    setSendingBot(false);
                  }
                }}
                className="inline-flex items-center gap-1.5 rounded-xl border border-[#34D399]/40 bg-[#34D399]/15 px-3.5 py-2 font-semibold text-[#34D399] hover:bg-[#34D399]/25 disabled:opacity-50"
              >
                {sendingBot ? "Sending..." : "Send Budget Order via Bot"}
              </button>
              <a
                href={waHref}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1.5 rounded-xl bg-[#5EEAD4] px-4 py-2 font-semibold text-[#0B0D12]"
              >
                Open in WhatsApp
              </a>
            </div>
          </div>
        </GlassCard>
      ) : null}

      {/* Plan Results */}
      {loading && !plan ? (
        <LoadingState message="Optimizing pack purchases for your budget..." />
      ) : error ? (
        error.includes("404") || error.toLowerCase().includes("not found") ? (
          <EmptyState
            title="Money Planner Ready (Connects in Phase 3)"
            description="Upload data first, and once Phase 3's /plan engine is enabled this screen optimizes pack quantities against your exact budget slider in real time."
          />
        ) : (
          <ErrorState message={error} onRetry={fetchPlan} />
        )
      ) : plan ? (
        <>
          {/* Summary Strip */}
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
            <GlassCard className="p-4">
              <span className="text-xs text-[#A0A6B4]">Planned Spend</span>
              <p className="mt-1 text-2xl font-bold text-[#5EEAD4] tabular">
                {formatINR(plan.spent)}
              </p>
              <span className="text-[11px] text-[#A0A6B4] tabular">
                of {formatINR(plan.effective_budget)} usable
              </span>
            </GlassCard>

            <GlassCard className="p-4">
              <span className="text-xs text-[#A0A6B4]">Remaining Cash</span>
              <p className="mt-1 text-2xl font-bold text-[#F4F5F7] tabular">
                {formatINR(plan.remaining_budget)}
              </p>
              <span className="text-[11px] text-[#A0A6B4]">Unallocated buffer</span>
            </GlassCard>

            <GlassCard className="p-4">
              <span className="text-xs text-[#A0A6B4]">Margin Protected</span>
              <p className="mt-1 text-2xl font-bold text-[#34D399] tabular">
                {formatINR(plan.total_margin_protected)}
              </p>
              <span className="text-[11px] text-[#A0A6B4] tabular">
                {plan.buy_now.length} SKUs funded now
              </span>
            </GlassCard>

            <GlassCard className="p-4">
              <span className="text-xs text-[#A0A6B4]">Sales at Risk (Waiting)</span>
              <p className="mt-1 text-2xl font-bold text-[#F87171] tabular">
                {formatINR(plan.sales_at_risk_waiting)}
              </p>
              <span className="text-[11px] text-[#A0A6B4] tabular">
                {plan.can_wait.length} SKUs deferred
              </span>
            </GlassCard>
          </div>

          <div className="grid grid-cols-1 gap-5 xl:grid-cols-2">
            {/* Buy Now List */}
            <div className="surface-solid overflow-hidden">
              <div className="flex items-center justify-between border-b border-white/10 px-5 py-4">
                <div className="flex items-center gap-2">
                  <CheckCircle2 className="h-4 w-4 text-[#34D399]" />
                  <h2 className="text-sm font-semibold text-[#F4F5F7]">
                    Buy Now ({plan.buy_now.length})
                  </h2>
                </div>
                <span className="text-xs text-[#5EEAD4] tabular">
                  Total: {formatINR(plan.spent)}
                </span>
              </div>
              <div className="max-h-[28rem] overflow-auto">
                <table className="w-full text-left text-xs">
                  <thead className="sticky top-0 bg-[#171C2B] text-[11px] uppercase text-[#A0A6B4]">
                    <tr>
                      <th className="px-4 py-2.5">Product</th>
                      <th className="px-4 py-2.5">Status</th>
                      <th className="px-4 py-2.5 text-right">Qty / Packs</th>
                      <th className="px-4 py-2.5 text-right">Cost</th>
                      <th className="px-4 py-2.5 text-right">Margin / ₹</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-white/[0.06]">
                    {plan.buy_now.length === 0 ? (
                      <tr>
                        <td colSpan={5} className="px-4 py-8 text-center text-[#A0A6B4]">
                          Increase budget to fit the smallest recommended pack.
                        </td>
                      </tr>
                    ) : (
                      plan.buy_now.map((item) => (
                        <tr key={item.product_id} className="hover:bg-white/[0.03]">
                          <td className="px-4 py-2.5">
                            <span className="block font-medium text-[#F4F5F7]">
                              {item.product_name}
                            </span>
                            <span className="text-[11px] text-[#A0A6B4]">
                              {item.product_id}
                            </span>
                          </td>
                          <td className="px-4 py-2.5">
                            <StatusBadge status={item.status} />
                          </td>
                          <td className="px-4 py-2.5 text-right tabular">
                            <span className="font-semibold text-[#5EEAD4]">
                              {item.packs_ordered} {UI_LABELS[lang].boxes}
                            </span>{" "}
                            <span className="text-[#A0A6B4]">({item.recommended_order_qty})</span>
                          </td>
                          <td className="px-4 py-2.5 text-right font-medium text-[#F4F5F7] tabular">
                            {formatINR(item.total_cost)}
                          </td>
                          <td className="px-4 py-2.5 text-right text-[#34D399] tabular">
                            {formatNumber(item.margin_per_rupee, 2)}×
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </div>

            {/* Can Wait List */}
            <div className="surface-solid overflow-hidden">
              <div className="flex items-center justify-between border-b border-white/10 px-5 py-4">
                <div className="flex items-center gap-2">
                  <AlertTriangle className="h-4 w-4 text-[#FBBF24]" />
                  <h2 className="text-sm font-semibold text-[#F4F5F7]">
                    Can Wait / Unfunded ({plan.can_wait.length})
                  </h2>
                </div>
                <span className="text-xs text-[#F87171] tabular">
                  Sales at risk: {formatINR(plan.sales_at_risk_waiting)}
                </span>
              </div>
              <div className="max-h-[28rem] overflow-auto">
                <table className="w-full text-left text-xs">
                  <thead className="sticky top-0 bg-[#171C2B] text-[11px] uppercase text-[#A0A6B4]">
                    <tr>
                      <th className="px-4 py-2.5">Product</th>
                      <th className="px-4 py-2.5">Status</th>
                      <th className="px-4 py-2.5 text-right">Needed Qty</th>
                      <th className="px-4 py-2.5 text-right">Needed Cost</th>
                      <th className="px-4 py-2.5 text-right">Margin Protected</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-white/[0.06]">
                    {plan.can_wait.length === 0 ? (
                      <tr>
                        <td colSpan={5} className="px-4 py-8 text-center text-[#34D399]">
                          All urgent orders fit within your budget!
                        </td>
                      </tr>
                    ) : (
                      (() => {
                        const fundedPids = new Set(plan.buy_now.map((b) => b.product_id));
                        return plan.can_wait.map((item) => {
                          const isPartialRemainder = fundedPids.has(item.product_id);
                          return (
                            <tr key={item.product_id} className="hover:bg-white/[0.03]">
                              <td className="px-4 py-2.5">
                                <span className="block font-medium text-[#F4F5F7]">
                                  {item.product_name}
                                </span>
                                <span className="flex flex-wrap items-center gap-1.5 text-[11px] text-[#A0A6B4]">
                                  <span>{item.product_id}</span>
                                  {isPartialRemainder ? (
                                    <span className="rounded bg-amber-400/15 px-1.5 py-0.5 text-[10px] font-medium text-[#FBBF24]">
                                      Remaining balance packs
                                    </span>
                                  ) : null}
                                </span>
                              </td>
                              <td className="px-4 py-2.5">
                                <StatusBadge status={item.status} />
                              </td>
                              <td className="px-4 py-2.5 text-right text-[#A0A6B4] tabular">
                                {item.recommended_order_qty}
                              </td>
                              <td className="px-4 py-2.5 text-right text-[#F4F5F7] tabular">
                                {formatINR(item.total_cost)}
                              </td>
                              <td className="px-4 py-2.5 text-right text-[#FBBF24] tabular">
                                {formatINR(item.margin_protected)}
                              </td>
                            </tr>
                          );
                        });
                      })()
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        </>
      ) : null}
    </div>
  );
}
