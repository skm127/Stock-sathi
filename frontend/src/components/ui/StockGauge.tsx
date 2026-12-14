import { cn } from "@/lib/utils";
import type { ProductStatus } from "@/types";

/**
 * Visual stock tank bar so low-literacy users see stock runway at a glance
 * (days_of_cover relative to lead time and 30-day healthy cushion).
 */
export function StockGauge({
  daysOfCover,
  leadTimeDays,
  status,
}: {
  daysOfCover: number | null;
  leadTimeDays: number;
  status: ProductStatus;
}) {
  if (daysOfCover === null) {
    return (
      <div className="h-2 w-full overflow-hidden rounded-full bg-white/[0.08]">
        <div className="h-full w-1/4 rounded-full bg-white/20" />
      </div>
    );
  }

  const maxDisplay = Math.max(leadTimeDays * 3, 30);
  const pct =
    status === "Dead" || daysOfCover >= 900
      ? 100
      : Math.max(4, Math.min(100, Math.round((daysOfCover / maxDisplay) * 100)));

  const barColor =
    status === "Critical"
      ? "bg-[#F87171]"
      : status === "Reorder"
        ? "bg-[#FBBF24]"
        : status === "Healthy"
          ? "bg-[#34D399]"
          : "bg-[#94A3B8]";

  return (
    <div className="space-y-1">
      <div
        className="h-2 w-full overflow-hidden rounded-full bg-white/[0.08]"
        aria-label={
          daysOfCover >= 900
            ? "No recent sales"
            : `Stock runway ${daysOfCover} days`
        }
      >
        <div
          className={cn("h-full rounded-full transition-[width] duration-150", barColor)}
          style={{ width: `${pct}%` }}
        />
      </div>
    </div>
  );
}
