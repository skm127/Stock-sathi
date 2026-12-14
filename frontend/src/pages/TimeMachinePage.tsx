import React from "react";
import { Calendar, Clock3, FlaskConical, Play, Trophy } from "lucide-react";
import { api } from "@/api/client";
import { GlassCard } from "@/components/ui/GlassCard";
import { SpeakButton } from "@/components/ui/SpeakButton";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/StateViews";
import type { AppLang } from "@/lib/i18n";
import { cn, formatINR, formatNumber } from "@/lib/utils";
import type { ReplayResponse } from "@/types";

export function TimeMachinePage({ lang = "en" }: { lang?: AppLang }) {
  const [cutoffDate, setCutoffDate] = React.useState("2026-11-10");
  const [replayDays, setReplayDays] = React.useState(30);
  const [result, setResult] = React.useState<ReplayResponse | null>(null);
  const [loading, setLoading] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  const handleRunReplay = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.runReplay({ cutoff_date: cutoffDate, days: replayDays });
      setResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Replay failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <p className="text-xs font-medium uppercase tracking-widest text-[#5EEAD4]">
            Signature Feature · Counterfactual Proof
          </p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-[#F4F5F7]">
            Time Machine Replay
          </h1>
          <p className="mt-1 text-sm text-[#A0A6B4]">
            Pick any past date. Models train strictly on sales before that date, then replay
            the next 30 days under both buying rules.
          </p>
        </div>

        <span className="inline-flex items-center gap-1.5 rounded-full border border-[#FBBF24]/40 bg-[#FBBF24]/15 px-3 py-1 text-xs font-semibold text-[#FBBF24]">
          <FlaskConical className="h-3.5 w-3.5" />
          SIMULATION · ZERO FUTURE LEAKAGE
        </span>
      </div>

      {/* Controls */}
      <GlassCard className="flex flex-wrap items-end justify-between gap-4 p-5">
        <div className="flex flex-wrap items-end gap-4">
          <div>
            <label htmlFor="cutoff-date" className="block text-xs text-[#A0A6B4]">
              Cutoff Date (Train ≤ Date)
            </label>
            <div className="mt-1.5 flex items-center gap-2 rounded-xl border border-white/15 bg-[#0B0D12] px-3 py-2">
              <Calendar className="h-4 w-4 text-[#5EEAD4]" />
              <input
                id="cutoff-date"
                type="date"
                value={cutoffDate}
                onChange={(e) => setCutoffDate(e.target.value)}
                className="bg-transparent text-sm text-[#F4F5F7] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5EEAD4]"
              />
            </div>
          </div>

          <div>
            <label htmlFor="replay-days" className="block text-xs text-[#A0A6B4]">
              Replay Window
            </label>
            <select
              id="replay-days"
              value={replayDays}
              onChange={(e) => setReplayDays(Number(e.target.value))}
              className="mt-1.5 rounded-xl border border-white/15 bg-[#0B0D12] px-3 py-2 text-sm text-[#F4F5F7] focus:border-[#5EEAD4] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5EEAD4]"
            >
              <option value={14}>14 days</option>
              <option value={30}>30 days</option>
              <option value={45}>45 days</option>
            </select>
          </div>
        </div>

        <button
          type="button"
          onClick={handleRunReplay}
          disabled={loading}
          className="inline-flex items-center gap-2 rounded-xl bg-[#5EEAD4] px-5 py-2.5 text-xs font-semibold text-[#0B0D12] transition-opacity duration-150 hover:opacity-90 disabled:opacity-50"
        >
          <Play className="h-3.5 w-3.5" />
          Run {replayDays}-Day Replay
        </button>
      </GlassCard>

      {loading ? (
        <LoadingState message="Replaying historical orders without future data..." />
      ) : error ? (
        error.includes("404") ? (
          <EmptyState
            title="Time Machine Connects in Phase 4"
            description="Once Phase 4's leakage-free replay simulator is wired, pick any past date here to compare fixed reorder rules vs. StockSaathi."
            icon={<Clock3 className="h-6 w-6" />}
          />
        ) : (
          <ErrorState message={error} onRetry={handleRunReplay} />
        )
      ) : result ? (
        <>
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#FBBF24]/30 bg-[#FBBF24]/10 px-4 py-3 text-xs text-[#FBBF24]">
            <span>
              {result.simulation_label} — Both rules started on {result.cutoff_date} with
              identical stock and lead times.
            </span>
            <SpeakButton
              lang={lang}
              text={
                lang === "hi"
                  ? `सिमुलेशन नतीजा: पुराने नियम में ${result.old_rule.stockout_days} दिन माल खत्म हुआ (${Math.round(result.old_rule.lost_sales_inr)} रुपये का नुकसान), जबकि स्टॉकसाथी में ${result.stocksaathi.stockout_days} दिन माल खत्म हुआ (${Math.round(result.stocksaathi.lost_sales_inr)} रुपये का नुकसान)।`
                  : `Simulation result: Old fixed reorder rule had ${result.old_rule.stockout_days} stockout days and ${Math.round(result.old_rule.lost_sales_inr)} rupees lost sales. StockSaathi had ${result.stocksaathi.stockout_days} stockout days and ${Math.round(result.stocksaathi.lost_sales_inr)} rupees lost sales.`
              }
            />
          </div>

          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <GlassCard className="space-y-3 p-6">
              <span className="text-xs font-medium uppercase tracking-wider text-[#A0A6B4]">
                Old Fixed Reorder Rule
              </span>
              <div className="grid grid-cols-3 gap-3 tabular">
                <div>
                  <span className="block text-[11px] text-[#A0A6B4]">Stockout Days</span>
                  <span className="mt-1 block text-2xl font-bold text-[#F87171]">
                    {result.old_rule.stockout_days}
                  </span>
                </div>
                <div>
                  <span className="block text-[11px] text-[#A0A6B4]">Lost Sales</span>
                  <span className="mt-1 block text-2xl font-bold text-[#F87171]">
                    {formatINR(result.old_rule.lost_sales_inr)}
                  </span>
                </div>
                <div>
                  <span className="block text-[11px] text-[#A0A6B4]">Avg Cash Held</span>
                  <span className="mt-1 block text-2xl font-bold text-[#F4F5F7]">
                    {formatINR(result.old_rule.avg_inventory_value_inr)}
                  </span>
                </div>
              </div>
            </GlassCard>

            <GlassCard className="space-y-3 border-[#5EEAD4]/35 p-6">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium uppercase tracking-wider text-[#5EEAD4]">
                  StockSaathi AI Rule (Simulated)
                </span>
                <Trophy className="h-4 w-4 text-[#5EEAD4]" />
              </div>
              <div className="grid grid-cols-3 gap-3 tabular">
                <div>
                  <span className="block text-[11px] text-[#A0A6B4]">Stockout Days</span>
                  <span className="mt-1 block text-2xl font-bold text-[#34D399]">
                    {result.stocksaathi.stockout_days}
                  </span>
                </div>
                <div>
                  <span className="block text-[11px] text-[#A0A6B4]">Lost Sales</span>
                  <span className="mt-1 block text-2xl font-bold text-[#34D399]">
                    {formatINR(result.stocksaathi.lost_sales_inr)}
                  </span>
                </div>
                <div>
                  <span className="block text-[11px] text-[#A0A6B4]">Avg Cash Held</span>
                  <span className="mt-1 block text-2xl font-bold text-[#5EEAD4]">
                    {formatINR(result.stocksaathi.avg_inventory_value_inr)}
                  </span>
                </div>
              </div>
            </GlassCard>
          </div>

          <div className="surface-solid overflow-hidden">
            <div className="border-b border-white/10 px-5 py-3.5">
              <h2 className="text-sm font-semibold text-[#F4F5F7]">
                Per-Product Replay Breakdown (Includes Any Baseline Wins)
              </h2>
            </div>
            <div className="max-h-96 overflow-auto">
              <table className="w-full text-left text-xs">
                <thead className="sticky top-0 bg-[#171C2B] text-[11px] uppercase text-[#A0A6B4]">
                  <tr>
                    <th className="px-4 py-3">Product</th>
                    <th className="px-4 py-3 text-right">Old Stockout Days</th>
                    <th className="px-4 py-3 text-right">StockSaathi Stockout</th>
                    <th className="px-4 py-3 text-right">Old Lost Sales</th>
                    <th className="px-4 py-3 text-right">StockSaathi Lost</th>
                    <th className="px-4 py-3 text-right">Winner</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-white/[0.06]">
                  {result.per_product.map((row) => (
                    <tr key={row.product_id} className="hover:bg-white/[0.03]">
                      <td className="px-4 py-2.5 font-medium text-[#F4F5F7]">
                        {row.product_name}{" "}
                        <span className="text-[#A0A6B4]">({row.product_id})</span>
                      </td>
                      <td className="px-4 py-2.5 text-right tabular">
                        {formatNumber(row.old_stockout_days, 0)}
                      </td>
                      <td className="px-4 py-2.5 text-right tabular">
                        {formatNumber(row.stocksaathi_stockout_days, 0)}
                      </td>
                      <td className="px-4 py-2.5 text-right tabular">
                        {formatINR(row.old_lost_sales_inr)}
                      </td>
                      <td className="px-4 py-2.5 text-right tabular">
                        {formatINR(row.stocksaathi_lost_sales_inr)}
                      </td>
                      <td className="px-4 py-2.5 text-right">
                        <span
                          className={cn(
                            "rounded-full border px-2 py-0.5 text-[11px] font-medium",
                            row.winner === "stocksaathi"
                              ? "border-[#34D399]/35 bg-[#34D399]/10 text-[#34D399]"
                              : row.winner === "old_rule"
                                ? "border-[#F87171]/35 bg-[#F87171]/10 text-[#F87171]"
                                : "border-white/15 bg-white/[0.05] text-[#A0A6B4]"
                          )}
                        >
                          {row.winner === "stocksaathi"
                            ? "StockSaathi"
                            : row.winner === "old_rule"
                              ? "Old Rule"
                              : "Tie"}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      ) : (
        <EmptyState
          title="Ready to Replay Past Sales"
          description="Choose a cutoff date above and run the 30-day counterfactual simulation."
          icon={<Clock3 className="h-6 w-6" />}
        />
      )}
    </div>
  );
}
