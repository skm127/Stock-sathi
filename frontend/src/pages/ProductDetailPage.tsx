import React from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, Award, Globe, Sparkles } from "lucide-react";
import {
  Area,
  Bar,
  BarChart,
  CartesianGrid,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "@/api/client";
import { GlassCard } from "@/components/ui/GlassCard";
import { ErrorState, LoadingState } from "@/components/ui/StateViews";
import { ConfidenceBadge, StatusBadge } from "@/components/ui/StatusBadge";
import { WhyPanel } from "@/components/WhyPanel";
import { cn, formatNumber } from "@/lib/utils";
import type { ProductDetailResponse } from "@/types";

export function ProductDetailPage() {
  const { id } = useParams<{ id: string }>();
  const [days, setDays] = React.useState(30);
  const [customDays, setCustomDays] = React.useState("45");
  const [lang, setLang] = React.useState<"en" | "hi" | "or">("en");
  const [detail, setDetail] = React.useState<ProductDetailResponse | null>(null);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);

  const loadDetail = React.useCallback(async () => {
    if (!id) return;
    setLoading(true);
    setError(null);
    try {
      const res = await api.getProductDetail(id, days, lang);
      setDetail(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load product details");
    } finally {
      setLoading(false);
    }
  }, [id, days, lang]);

  React.useEffect(() => {
    loadDetail();
  }, [loadDetail]);

  if (loading) {
    return <LoadingState message="Loading product history, forecast, and model scores..." />;
  }
  if (error || !detail) {
    return (
      <ErrorState
        message={error ?? "Product not found"}
        onRetry={loadDetail}
      />
    );
  }

  const { item } = detail;
  const chartSeries = detail.series.map((pt) => ({
    ...pt,
    band: pt.p10 !== null && pt.p90 !== null ? [pt.p10, pt.p90] : null,
  }));

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <Link
            to="/"
            className="inline-flex items-center gap-1.5 text-xs font-medium text-[#5EEAD4] hover:underline"
          >
            <ArrowLeft className="h-3.5 w-3.5" /> Back to Today
          </Link>
          <div className="mt-2 flex flex-wrap items-center gap-2.5">
            <h1 className="text-2xl font-semibold tracking-tight text-[#F4F5F7]">
              {item.product_name}
            </h1>
            <StatusBadge status={item.status} />
            <ConfidenceBadge confidence={item.confidence} />
          </div>
          <p className="mt-1 text-xs text-[#A0A6B4]">
            {item.product_id} · {item.category} · {item.history_days} days history · Winning model:{" "}
            <span className="font-medium text-[#5EEAD4]">{item.winning_model}</span>
          </p>
        </div>

        {/* Language & Horizon Switcher */}
        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex items-center gap-1 rounded-xl border border-white/10 bg-white/[0.04] p-1 text-xs">
            <Globe className="mx-1.5 h-3.5 w-3.5 text-[#A0A6B4]" />
            {(
              [
                { code: "en", label: "EN" },
                { code: "hi", label: "हिन्दी" },
                { code: "or", label: "ଓଡ଼ିଆ" },
              ] as const
            ).map((l) => (
              <button
                key={l.code}
                type="button"
                onClick={() => setLang(l.code)}
                className={cn(
                  "rounded-lg px-2.5 py-1 transition-colors duration-150",
                  lang === l.code
                    ? "bg-[#5EEAD4] font-semibold text-[#0B0D12]"
                    : "text-[#A0A6B4] hover:text-[#F4F5F7]"
                )}
              >
                {l.label}
              </button>
            ))}
          </div>

          <div className="inline-flex items-center gap-1 rounded-xl border border-white/10 bg-white/[0.04] p-1 text-xs">
            {[7, 14, 30].map((d) => (
              <button
                key={d}
                type="button"
                onClick={() => setDays(d)}
                className={cn(
                  "rounded-lg px-2.5 py-1 tabular transition-colors duration-150",
                  days === d
                    ? "bg-[#5EEAD4] font-semibold text-[#0B0D12]"
                    : "text-[#A0A6B4] hover:text-[#F4F5F7]"
                )}
              >
                {d}d
              </button>
            ))}
            <input
              type="number"
              min={1}
              max={90}
              value={customDays}
              onChange={(e) => setCustomDays(e.target.value)}
              onBlur={() => {
                const n = Math.max(1, Math.min(90, Number(customDays) || 30));
                setCustomDays(String(n));
                setDays(n);
              }}
              aria-label="Custom forecast days up to 90"
              className="w-12 rounded-lg bg-[#0B0D12] px-1.5 py-1 text-center text-xs text-[#F4F5F7] tabular focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5EEAD4]"
            />
          </div>
        </div>
      </div>

      {/* History & Forecast Chart */}
      <GlassCard className="space-y-4 p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold text-[#F4F5F7]">
              Daily Sales & {days}-Day Forecast Band (P10–P90)
            </h2>
            <p className="text-xs text-[#A0A6B4]">
              {item.forecast_allowed && detail.total_forecast !== null
                ? `Projected ${days}-day demand: ${formatNumber(detail.total_forecast, 0)} units (likely range ${formatNumber(detail.p10_total, 0)}–${formatNumber(detail.p90_total, 0)})`
                : item.insufficient_reason ?? "No forecast generated"}
            </p>
          </div>
          <div className="flex items-center gap-4 text-[11px] text-[#A0A6B4]">
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2 w-2 rounded-full bg-[#F4F5F7]" /> Actuals
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2 w-2 rounded-full bg-[#5EEAD4]" /> Forecast
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2 w-2 rounded-full bg-[#F87171]" /> Anomaly
            </span>
          </div>
        </div>

        <div className="h-72 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={chartSeries} margin={{ top: 10, right: 12, left: -12, bottom: 0 }}>
              <CartesianGrid stroke="rgba(255,255,255,0.06)" vertical={false} />
              <XAxis
                dataKey="date"
                tick={{ fill: "#A0A6B4", fontSize: 10 }}
                tickLine={false}
                axisLine={{ stroke: "rgba(255,255,255,0.1)" }}
                minTickGap={24}
              />
              <YAxis
                tick={{ fill: "#A0A6B4", fontSize: 10 }}
                tickLine={false}
                axisLine={false}
              />
              <Tooltip
                contentStyle={{
                  backgroundColor: "#121621",
                  border: "1px solid rgba(255,255,255,0.12)",
                  borderRadius: "12px",
                  color: "#F4F5F7",
                  fontSize: "12px",
                }}
                formatter={(value, name) => {
                  if (Array.isArray(value) && value.length === 2) {
                    return [`${formatNumber(Number(value[0]), 1)} – ${formatNumber(Number(value[1]), 1)}`, name];
                  }
                  return [formatNumber(Number(value), 1), name];
                }}
              />
              <Area
                type="monotone"
                dataKey="band"
                stroke="none"
                fill="rgba(94, 234, 212, 0.14)"
                name="P10–P90 Likely Range"
              />
              <Line
                type="monotone"
                dataKey="actual"
                stroke="#F4F5F7"
                strokeWidth={1.75}
                dot={(props) => {
                  const { cx, cy, payload } = props;
                  if (payload?.is_anomaly && cx !== undefined && cy !== undefined) {
                    return (
                      <circle
                        key={`anom-${payload.date}`}
                        cx={cx}
                        cy={cy}
                        r={5}
                        fill="#F87171"
                        stroke="#0B0D12"
                        strokeWidth={1.5}
                      />
                    );
                  }
                  return <g key={`dot-${payload?.date ?? cx}`} />;
                }}
                name="Actual Units"
                connectNulls={false}
              />
              <Line
                type="monotone"
                dataKey="forecast"
                stroke="#5EEAD4"
                strokeWidth={2.25}
                strokeDasharray="5 4"
                dot={false}
                name="Forecast"
                connectNulls={false}
              />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      </GlassCard>

      {/* Why Panel */}
      <WhyPanel item={item} />

      {/* Competing Model Scores & Anomalies */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <GlassCard className="space-y-3 p-5">
          <div className="flex items-center gap-2">
            <Award className="h-4 w-4 text-[#5EEAD4]" />
            <h3 className="text-sm font-semibold text-[#F4F5F7]">
              Competing Model Backtest (Lowest WAPE Wins)
            </h3>
          </div>
          {Object.keys(detail.model_scores).length === 0 ? (
            <p className="text-xs text-[#A0A6B4]">
              Rolling multi-model tournament scores populate when ≥60 days of history are available.
            </p>
          ) : (
            <div className="space-y-2">
              {Object.entries(detail.model_scores).map(([modelName, wape]) => {
                const isWinner = modelName === item.winning_model;
                return (
                  <div
                    key={modelName}
                    className={cn(
                      "flex items-center justify-between rounded-xl border px-3.5 py-2.5 text-xs",
                      isWinner
                        ? "border-[#5EEAD4]/40 bg-[#5EEAD4]/10 text-[#F4F5F7]"
                        : "border-white/10 bg-[#121621] text-[#A0A6B4]"
                    )}
                  >
                    <span className="font-medium">
                      {modelName} {isWinner ? "· Winner" : ""}
                    </span>
                    <span className="font-semibold tabular">
                      {(wape * 100).toFixed(1)}% WAPE
                    </span>
                  </div>
                );
              })}
            </div>
          )}
        </GlassCard>

        <GlassCard className="space-y-3 p-5">
          <div className="flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-[#FBBF24]" />
            <h3 className="text-sm font-semibold text-[#F4F5F7]">
              Detected Anomalies & Structural Shifts ({detail.anomalies.length})
            </h3>
          </div>
          {detail.anomalies.length === 0 ? (
            <p className="text-xs text-[#A0A6B4]">
              No unusual spikes, stockout zero-runs, or 30%+ trend shifts flagged on this product.
            </p>
          ) : (
            <div className="space-y-2">
              {detail.anomalies.map((a, idx) => (
                <div
                  key={`${a.date}-${idx}`}
                  className="flex items-center justify-between rounded-xl border border-white/10 bg-[#121621] px-3.5 py-2.5 text-xs"
                >
                  <div>
                    <span className="font-medium text-[#F4F5F7]">{a.anomaly_type}</span>
                    <span className="ml-2 text-[#A0A6B4]">{a.date}</span>
                  </div>
                  <span className="text-[#FBBF24] tabular">
                    {a.robust_z !== null
                      ? `z = ${formatNumber(a.robust_z, 1)}`
                      : a.pct_change !== null
                        ? `${a.pct_change > 0 ? "+" : ""}${formatNumber(a.pct_change, 1)}%`
                        : "Flagged"}
                  </span>
                </div>
              ))}
            </div>
          )}
        </GlassCard>
      </div>

      {/* Weekday Demand Pattern */}
      <GlassCard className="space-y-3 p-5">
        <div className="flex flex-col justify-between gap-1 sm:flex-row sm:items-center">
          <div>
            <h3 className="text-sm font-semibold text-[#F4F5F7]">
              Weekday Demand Rhythm (Mon–Sun)
            </h3>
            <p className="text-xs text-[#A0A6B4]">
              Average daily units sold by day of week — spots weekend rushes vs quiet weekdays.
            </p>
          </div>
          {detail.weekday_pattern && detail.weekday_pattern.length > 0 ? (
            (() => {
              const weekdayPattern = detail.weekday_pattern ?? [];
              const peak = weekdayPattern.reduce((best, cur) =>
                cur.avg_units > best.avg_units ? cur : best
              );
              return (
                <span className="rounded-lg border border-[#5EEAD4]/30 bg-[#5EEAD4]/10 px-2.5 py-1 text-xs font-medium text-[#5EEAD4] tabular">
                  Peak Day: {peak.day} ({peak.vs_avg_pct >= 0 ? "+" : ""}
                  {formatNumber(peak.vs_avg_pct, 0)}% vs avg)
                </span>
              );
            })()
          ) : null}
        </div>
        {!detail.weekday_pattern || detail.weekday_pattern.length === 0 ? (
          <p className="text-xs text-[#A0A6B4]">
            Weekday breakdown unlocks once at least 14 days of sales history are recorded.
          </p>
        ) : (
          <div className="h-52 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={detail.weekday_pattern} margin={{ top: 8, right: 8, left: -12, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" vertical={false} />
                <XAxis dataKey="day" stroke="#A0A6B4" fontSize={11} tickLine={false} />
                <YAxis stroke="#A0A6B4" fontSize={11} tickLine={false} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#121621",
                    borderColor: "rgba(255,255,255,0.12)",
                    borderRadius: "12px",
                    fontSize: "12px",
                    color: "#F4F5F7",
                  }}
                  formatter={(value: number | string, _name, item) => [
                    `${formatNumber(Number(value), 2)} units/day (${item?.payload?.vs_avg_pct >= 0 ? "+" : ""}${formatNumber(item?.payload?.vs_avg_pct ?? 0, 1)}% vs avg)`,
                    "Avg Sales",
                  ]}
                />
                <Bar dataKey="avg_units" fill="#5EEAD4" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </GlassCard>
    </div>
  );
}
