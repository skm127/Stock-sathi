import React from "react";
import { Box, Calculator, ChevronDown, ChevronUp, ShieldCheck, Sparkles, Truck, TrendingUp } from "lucide-react";
import { GlassCard } from "@/components/ui/GlassCard";
import { SpeakButton } from "@/components/ui/SpeakButton";
import { StockGauge } from "@/components/ui/StockGauge";
import { UI_LABELS, type AppLang } from "@/lib/i18n";
import { formatINR, formatNumber } from "@/lib/utils";
import type { ActionItem } from "@/types";

export function WhyPanel({
  item,
  lang = "en",
}: {
  item: ActionItem;
  lang?: AppLang;
}) {
  const [showFormula, setShowFormula] = React.useState(false);
  const t = UI_LABELS[lang];
  const d = item.daily_demand;
  const s = item.daily_error;
  const l = item.lead_time_days;
  const r = 7;
  const z = 1.65;
  const boxes =
    item.recommended_order_qty > 0
      ? Math.max(1, Math.ceil(item.recommended_order_qty / Math.max(1, item.pack_size)))
      : 0;

  return (
    <GlassCard className="space-y-4 p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Calculator className="h-4 w-4 text-[#5EEAD4]" />
          <h3 className="text-sm font-semibold text-[#F4F5F7]">
            Why This Recommendation?
          </h3>
        </div>
        <div className="flex items-center gap-2">
          <SpeakButton text={item.explanation_text} lang={lang} />
          <span className="inline-flex items-center gap-1 rounded-full border border-[#5EEAD4]/30 bg-[#5EEAD4]/10 px-2.5 py-0.5 text-[11px] font-medium text-[#5EEAD4]">
            {item.explanation_source === "llm" ? (
              <>
                <Sparkles className="h-3 w-3" /> Verified AI Wording
              </>
            ) : (
              <>
                <ShieldCheck className="h-3 w-3" /> Verified Facts
              </>
            )}
          </span>
        </div>
      </div>

      {/* Plain spoken sentence */}
      <p className="rounded-xl border border-white/10 bg-white/[0.04] p-3.5 text-sm leading-relaxed text-[#F4F5F7]">
        {item.explanation_text}
      </p>

      {/* 3-Step Visual Story for non-technical / low-literacy shopkeepers */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <div className="rounded-xl border border-white/10 bg-[#121621] p-3.5">
          <div className="flex items-center gap-1.5 text-[11px] text-[#A0A6B4]">
            <TrendingUp className="h-3.5 w-3.5 text-[#5EEAD4]" />
            <span>1. {t.sellsPerDay}</span>
          </div>
          <span className="mt-1.5 block text-lg font-bold text-[#F4F5F7] tabular">
            {d !== null ? `${formatNumber(d, 1)} pcs / day` : "—"}
          </span>
          <span className="text-[11px] text-[#A0A6B4]">
            Normal swing: ±{s !== null ? formatNumber(s, 1) : "—"}
          </span>
        </div>

        <div className="space-y-2 rounded-xl border border-white/10 bg-[#121621] p-3.5">
          <div className="flex items-center gap-1.5 text-[11px] text-[#A0A6B4]">
            <Truck className="h-3.5 w-3.5 text-[#FBBF24]" />
            <span>2. {t.daysLeft} vs {t.deliveryDays}</span>
          </div>
          <span className="block text-lg font-bold text-[#F4F5F7] tabular">
            {item.days_of_cover === null
              ? "—"
              : item.days_of_cover >= 900
                ? "No recent sales"
                : `${formatNumber(item.days_of_cover, 1)}d`}{" "}
            vs {l}d
          </span>
          <StockGauge
            daysOfCover={item.days_of_cover}
            leadTimeDays={l}
            status={item.status}
          />
        </div>

        <div className="rounded-xl border border-white/10 bg-[#121621] p-3.5">
          <div className="flex items-center gap-1.5 text-[11px] text-[#A0A6B4]">
            <Box className="h-3.5 w-3.5 text-[#5EEAD4]" />
            <span>3. {t.orderNow}</span>
          </div>
          <span className="mt-1.5 block text-lg font-bold text-[#5EEAD4] tabular">
            {boxes > 0
              ? `${boxes} ${t.boxes} (${item.recommended_order_qty} pcs)`
              : item.forecast_allowed
                ? "No Order Needed"
                : "Need ≥14d history"}
          </span>
          <span className="text-[11px] text-[#A0A6B4] tabular">
            {item.order_cost > 0 ? `Est. Spend: ${formatINR(item.order_cost)}` : `Pack size ×${item.pack_size}`}
          </span>
        </div>
      </div>

      {/* Collapsible exact math formula for technical judges */}
      <div>
        <button
          type="button"
          onClick={() => setShowFormula((v) => !v)}
          className="inline-flex items-center gap-1.5 text-xs font-medium text-[#A0A6B4] hover:text-[#F4F5F7]"
        >
          {showFormula ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
          {showFormula ? "Hide exact math formula" : "Show exact math formula & inputs"}
        </button>

        {showFormula ? (
          <div className="mt-2.5 space-y-2 rounded-xl border border-white/10 bg-[#121621] p-3.5 text-xs text-[#A0A6B4] tabular">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span>
                Stock on hand: {item.current_stock ?? "Blank"} · On order: {item.on_order_qty} ·
                Lead time: {l}d {item.lead_time_assumed ? "(assumed)" : ""}
              </span>
            </div>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span>Reorder Point = d × L + 1.65 × σ × √L</span>
              <span className="font-semibold text-[#F4F5F7]">
                {item.reorder_point !== null ? `${formatNumber(item.reorder_point, 1)} units` : "—"}
              </span>
            </div>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span>
                Order Qty = d × ({l} + {r}) + {z} × σ × √({l + r}) − stock − on_order (pack ×
                {item.pack_size})
              </span>
              <span className="font-semibold text-[#5EEAD4]">
                {item.recommended_order_qty} units ({formatINR(item.order_cost)})
              </span>
            </div>
          </div>
        ) : null}
      </div>
    </GlassCard>
  );
}
