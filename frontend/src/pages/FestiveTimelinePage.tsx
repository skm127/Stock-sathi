import React from "react";
import { Link } from "react-router-dom";
import {
  Box,
  Calendar,
  CalendarHeart,
  CalendarPlus,
  Clock,
  MessageSquareShare,
  Sparkles,
  Wallet,
} from "lucide-react";
import { api } from "@/api/client";
import { GlassCard } from "@/components/ui/GlassCard";
import { SpeakButton } from "@/components/ui/SpeakButton";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/StateViews";
import { useAutoSync } from "@/hooks/useAutoSync";
import type { AppLang } from "@/lib/i18n";
import { cn, formatINR, formatNumber } from "@/lib/utils";
import type { FestiveTimelineEvent, FestiveTimelineResponse } from "@/types";

export function FestiveTimelinePage({ lang = "en" }: { lang?: AppLang }) {
  const [data, setData] = React.useState<FestiveTimelineResponse | null>(null);
  const [selectedId, setSelectedId] = React.useState<string | null>(null);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);
  const [activating, setActivating] = React.useState(false);
  const [activatedMsg, setActivatedMsg] = React.useState<string | null>(null);
  const [waOpen, setWaOpen] = React.useState(false);

  const [evOpen, setEvOpen] = React.useState(false);
  const [evName, setEvName] = React.useState("Local Wedding Week");
  const [evStart, setEvStart] = React.useState("2026-12-22");
  const [evEnd, setEvEnd] = React.useState("2026-12-27");
  const [evUplift, setEvUplift] = React.useState("40");

  const loadTimeline = React.useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.getFestiveTimeline();
      setData(res);
      if (res.events.length > 0) {
        setSelectedId((prev) =>
          prev && res.events.some((e) => e.id === prev) ? prev : res.events[0].id
        );
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to load festive timeline";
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
    loadTimeline();
  }, [loadTimeline]);

  useAutoSync(loadTimeline);

  const selected: FestiveTimelineEvent | null =
    data?.events.find((e) => e.id === selectedId) ?? data?.events[0] ?? null;

  const handleActivateEvent = async (ev: FestiveTimelineEvent) => {
    setActivating(true);
    setActivatedMsg(null);
    try {
      const created = await api.createEvent({
        name: ev.name,
        start_date: ev.start_date,
        end_date: ev.end_date,
        uplift_pct: ev.uplift_pct,
      });
      setActivatedMsg(
        `${created.name} (+${created.uplift_pct}% ${created.source === "historical" ? "from past sales" : "estimate"}) is now active in Today's forecasts & Money Planner.`
      );
      await loadTimeline();
    } finally {
      setActivating(false);
    }
  };

  const handleCreateCustom = async (e: React.FormEvent) => {
    e.preventDefault();
    setActivating(true);
    try {
      await api.createEvent({
        name: evName,
        start_date: evStart,
        end_date: evEnd,
        uplift_pct: Number(evUplift) || 30,
      });
      setEvOpen(false);
      await loadTimeline();
    } finally {
      setActivating(false);
    }
  };

  if (loading) return <LoadingState message="Building festive calendar and stock prep plan..." />;
  if (error) return <ErrorState message={error} onRetry={loadTimeline} />;
  if (!data || data.events.length === 0) {
    return (
      <EmptyState
        title="No Shop Data Loaded Yet"
        description="Upload your sales & inventory CSVs or load the Sample Grocery Dataset on Upload & Health to unlock upcoming festival stock timelines."
        icon={<CalendarHeart className="h-6 w-6" />}
      />
    );
  }

  const extraItems = (selected?.stocks_needed ?? []).filter((s) => s.extra_units_to_order > 0);
  const waText = selected
    ? [
        `StockSaathi Festive Stock Order — ${selected.name} (${selected.start_date}..${selected.end_date}):`,
        ...extraItems.map(
          (s, i) =>
            `${i + 1}. ${s.product_name}: ${s.extra_boxes_to_order} Boxes (${s.extra_units_to_order} pcs) — Order by ${s.order_by_date}`
        ),
        `Estimated Extra Stock Spend: ${formatINR(selected.total_extra_cost)}`,
      ].join("\n")
    : "";

  const spokenSummary = selected
    ? lang === "hi"
      ? `${selected.name} ${selected.is_active_now ? "अभी चल रहा है" : `${selected.days_until} दिन में आ रहा है`}। बिक्री में ${selected.uplift_pct} प्रतिशत बढ़त की उम्मीद है। ${selected.total_extra_boxes} अतिरिक्त पेटी (${Math.round(selected.total_extra_cost)} रुपये) ${selected.order_by_date} तक मँगवा लें।`
      : lang === "or"
        ? `${selected.name} ${selected.is_active_now ? "ଏବେ ଚାଲିଛି" : `${selected.days_until} ଦିନରେ ଆସୁଛି`}। ${selected.total_extra_boxes}ଟି ଅଧିକ ପେଟି (${Math.round(selected.total_extra_cost)} ଟଙ୍କା) ${selected.order_by_date} ସୁଦ୍ଧା ଅର୍ଡର କରନ୍ତୁ।`
        : `${selected.name} ${selected.is_active_now ? "is active right now" : `starts in ${selected.days_until} days`}. Expected demand lift is ${selected.uplift_pct} percent. Order ${selected.total_extra_boxes} extra boxes costing ${Math.round(selected.total_extra_cost)} rupees by ${selected.order_by_date}.`
    : "";

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <p className="text-xs font-medium uppercase tracking-widest text-[#5EEAD4]">
            {data.state} Festive Calendar · Proactive Stock Prep
          </p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-[#F4F5F7]">
            {data.state} 2027 Festive Timelines &amp; Stocks Needed
          </h1>
          <p className="mt-1 text-sm text-[#A0A6B4]">
            Upcoming occasions automatically matched to your store profile ({data.state}).
          </p>
          {data.planning_disclaimer ? (
            <p className="mt-1.5 text-[11px] text-[#FBBF24]">
              Note: {data.planning_disclaimer}
            </p>
          ) : null}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {selected ? <SpeakButton text={spokenSummary} lang={lang} /> : null}
          <button
            type="button"
            onClick={() => setEvOpen((v) => !v)}
            className="inline-flex items-center gap-1.5 rounded-xl bg-[#5EEAD4] px-4 py-2 text-xs font-semibold text-[#0B0D12]"
          >
            <CalendarPlus className="h-3.5 w-3.5" />
            Add Wedding / Local Event
          </button>
        </div>
      </div>

      {activatedMsg ? (
        <GlassCard className="border-[#34D399]/35 bg-[#34D399]/10 p-4 text-xs text-[#34D399]">
          {activatedMsg}
        </GlassCard>
      ) : null}

      {evOpen ? (
        <GlassCard className="space-y-3 border-[#5EEAD4]/35 p-5">
          <h2 className="text-sm font-semibold text-[#F4F5F7]">
            Schedule Custom Festival / Local Wedding Week
          </h2>
          <form onSubmit={handleCreateCustom} className="grid grid-cols-1 gap-3 sm:grid-cols-5">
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
              placeholder="Uplift %"
              className="rounded-xl border border-white/15 bg-[#0B0D12] px-3 py-2 text-xs text-[#F4F5F7] tabular focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5EEAD4]"
            />
            <button
              type="submit"
              disabled={activating}
              className="rounded-xl bg-[#5EEAD4] px-4 py-2 text-xs font-semibold text-[#0B0D12]"
            >
              Add to Timeline
            </button>
          </form>
        </GlassCard>
      ) : null}

      {/* Chronological Timeline Strip */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {data.events.map((ev) => {
          const isSel = selected?.id === ev.id;
          return (
            <button
              key={ev.id}
              type="button"
              onClick={() => setSelectedId(ev.id)}
              className={cn(
                "glass flex flex-col justify-between p-4 text-left transition-colors duration-150",
                isSel
                  ? "border-[#5EEAD4]/60 bg-[#5EEAD4]/[0.10]"
                  : "hover:bg-white/[0.08]"
              )}
            >
              <div>
                <div className="flex items-center justify-between gap-2">
                  <span
                    className={cn(
                      "rounded-full border px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider",
                      ev.is_active_now
                        ? "border-[#34D399]/40 bg-[#34D399]/15 text-[#34D399]"
                        : ev.days_until <= 35
                          ? "border-[#FBBF24]/40 bg-[#FBBF24]/15 text-[#FBBF24]"
                          : "border-white/15 bg-white/[0.06] text-[#A0A6B4]"
                    )}
                  >
                    {ev.is_active_now ? "Active Now" : `In ${ev.days_until} days`}
                  </span>
                  <span className="text-[11px] font-semibold text-[#5EEAD4] tabular">
                    +{ev.uplift_pct}%
                  </span>
                </div>

                <h2 className="mt-2.5 text-sm font-semibold text-[#F4F5F7]">
                  {ev.name}
                </h2>
                <p className="mt-0.5 flex items-center gap-1 text-[11px] text-[#A0A6B4] tabular">
                  <Calendar className="h-3 w-3" />
                  {ev.date_label ? `${ev.date_label} (${ev.start_date})` : `${ev.start_date} to ${ev.end_date}`}
                </p>
              </div>

              <div className="mt-3 flex items-center justify-between border-t border-white/10 pt-2.5 text-[11px] tabular">
                <span className="text-[#A0A6B4]">
                  {ev.total_extra_boxes} extra boxes
                </span>
                <span className="font-semibold text-[#F4F5F7]">
                  {formatINR(ev.total_extra_cost)}
                </span>
              </div>
            </button>
          );
        })}
      </div>

      {/* Selected Festival Stock Prep Details */}
      {selected ? (
        <div className="space-y-4">
          <GlassCard className="space-y-4 p-5">
            <div className="flex flex-col justify-between gap-4 lg:flex-row lg:items-center">
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="text-lg font-semibold text-[#F4F5F7]">
                    {selected.name} — Stocks Needed
                  </h2>
                  <span className="rounded-full border border-[#5EEAD4]/35 bg-[#5EEAD4]/10 px-2.5 py-0.5 text-[11px] text-[#5EEAD4]">
                    {selected.uplift_source === "historical"
                      ? `Verified from Past Sales (+${selected.uplift_pct}%)`
                      : selected.uplift_source === "owner_estimate"
                        ? `Owner Estimate (+${selected.uplift_pct}%)`
                        : `Category Estimate (+${selected.uplift_pct}%)`}
                  </span>
                </div>
                <p className="mt-1 text-xs text-[#A0A6B4]">{selected.prep_note}</p>
                <p className="mt-1 flex items-center gap-1.5 text-xs text-[#FBBF24] tabular">
                  <Clock className="h-3.5 w-3.5" />
                  Order Deadline: <strong>{selected.order_by_date}</strong> ({selected.prep_window_days}-day prep window)
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                {selected.kind !== "custom_event" ? (
                  <button
                    type="button"
                    disabled={activating}
                    onClick={() => handleActivateEvent(selected)}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-[#5EEAD4] px-4 py-2 text-xs font-semibold text-[#0B0D12]"
                  >
                    <Sparkles className="h-3.5 w-3.5" />
                    Apply Uplift to Forecast
                  </button>
                ) : null}

                <button
                  type="button"
                  onClick={() => setWaOpen((v) => !v)}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-white/15 bg-white/[0.06] px-3.5 py-2 text-xs font-medium text-[#F4F5F7]"
                >
                  <MessageSquareShare className="h-3.5 w-3.5 text-[#5EEAD4]" />
                  WhatsApp Festive Slip
                </button>

                <Link
                  to="/planner"
                  className="inline-flex items-center gap-1.5 rounded-xl border border-white/15 bg-white/[0.06] px-3.5 py-2 text-xs font-medium text-[#F4F5F7]"
                >
                  <Wallet className="h-3.5 w-3.5 text-[#5EEAD4]" />
                  Money Planner
                </Link>
              </div>
            </div>

            {waOpen ? (
              <div className="space-y-2 rounded-xl border border-[#5EEAD4]/35 bg-[#0B0D12] p-4">
                <pre className="max-h-40 overflow-auto text-xs whitespace-pre-wrap text-[#F4F5F7]">
                  {waText}
                </pre>
                <div className="flex justify-end">
                  <a
                    href={`https://wa.me/?text=${encodeURIComponent(waText)}`}
                    target="_blank"
                    rel="noreferrer"
                    className="rounded-xl bg-[#5EEAD4] px-4 py-1.5 text-xs font-semibold text-[#0B0D12]"
                  >
                    Open in WhatsApp
                  </a>
                </div>
              </div>
            ) : null}

            <div className="grid grid-cols-3 gap-3 border-t border-white/10 pt-4 text-xs tabular">
              <div>
                <span className="text-[#A0A6B4]">Extra Boxes Needed</span>
                <p className="mt-0.5 text-xl font-bold text-[#5EEAD4]">
                  {formatNumber(selected.total_extra_boxes, 0)} Boxes
                </p>
              </div>
              <div>
                <span className="text-[#A0A6B4]">Extra Units</span>
                <p className="mt-0.5 text-xl font-bold text-[#F4F5F7]">
                  {formatNumber(selected.total_extra_units, 0)} pcs
                </p>
              </div>
              <div>
                <span className="text-[#A0A6B4]">Est. Extra Stock Budget</span>
                <p className="mt-0.5 text-xl font-bold text-[#FBBF24]">
                  {formatINR(selected.total_extra_cost)}
                </p>
              </div>
            </div>
          </GlassCard>

          <div className="surface-solid overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-white/10 bg-[#171C2B] text-[11px] uppercase text-[#A0A6B4]">
                <tr>
                  <th className="px-4 py-3">Product</th>
                  <th className="px-4 py-3 text-right">Uplift</th>
                  <th className="px-4 py-3 text-right">Stock Now</th>
                  <th className="px-4 py-3 text-right">Expected Fest Sales</th>
                  <th className="px-4 py-3 text-right">Extra Boxes to Order</th>
                  <th className="px-4 py-3 text-right">Order By</th>
                  <th className="px-4 py-3 text-right">Est. Cost</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/[0.06]">
                {selected.stocks_needed.map((s) => (
                  <tr key={s.product_id} className="hover:bg-white/[0.03]">
                    <td className="px-4 py-3">
                      <span className="block font-medium text-[#F4F5F7]">
                        {s.product_name}
                      </span>
                      <span className="text-[11px] text-[#A0A6B4]">
                        {s.product_id} · {s.category}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-right tabular">
                      <span className="text-[#5EEAD4]">+{s.uplift_pct}%</span>
                      <span className="block text-[10px] text-[#A0A6B4]">
                        {s.source === "historical" ? "past sales" : "estimate"}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-right tabular">
                      {s.current_stock !== null ? formatNumber(s.current_stock, 0) : "—"}
                    </td>
                    <td className="px-4 py-3 text-right tabular">
                      {formatNumber(s.expected_fest_units, 0)} pcs
                    </td>
                    <td className="px-4 py-3 text-right tabular">
                      {s.extra_units_to_order > 0 ? (
                        <span className="inline-flex items-center gap-1 font-semibold text-[#5EEAD4]">
                          <Box className="h-3.5 w-3.5" />
                          {s.extra_boxes_to_order} Boxes ({s.extra_units_to_order})
                        </span>
                      ) : (
                        <span className="text-[#34D399]">Covered</span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-right text-[#FBBF24] tabular">
                      {s.order_by_date}
                    </td>
                    <td className="px-4 py-3 text-right font-medium text-[#F4F5F7] tabular">
                      {s.estimated_cost > 0 ? formatINR(s.estimated_cost) : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ) : null}
    </div>
  );
}
