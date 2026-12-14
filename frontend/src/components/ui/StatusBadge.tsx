import {
  AlertTriangle,
  Ban,
  CheckCircle2,
  Clock,
  Eye,
  HelpCircle,
  PauseCircle,
  RefreshCw,
  Scale,
} from "lucide-react";
import { cn } from "@/lib/utils";
import type { ConfidenceTier, ProductStatus } from "@/types";

const STATUS_META: Record<
  ProductStatus,
  { color: string; bg: string; border: string; icon: typeof AlertTriangle }
> = {
  Critical: {
    color: "text-[#F87171]",
    bg: "bg-[#F87171]/12",
    border: "border-[#F87171]/35",
    icon: AlertTriangle,
  },
  Reorder: {
    color: "text-[#FBBF24]",
    bg: "bg-[#FBBF24]/12",
    border: "border-[#FBBF24]/35",
    icon: RefreshCw,
  },
  Healthy: {
    color: "text-[#34D399]",
    bg: "bg-[#34D399]/12",
    border: "border-[#34D399]/35",
    icon: CheckCircle2,
  },
  Slow: {
    color: "text-[#94A3B8]",
    bg: "bg-[#94A3B8]/12",
    border: "border-[#94A3B8]/30",
    icon: PauseCircle,
  },
  Dead: {
    color: "text-[#94A3B8]",
    bg: "bg-[#64748B]/18",
    border: "border-[#64748B]/40",
    icon: Ban,
  },
  "Insufficient Data": {
    color: "text-[#A0A6B4]",
    bg: "bg-white/[0.06]",
    border: "border-white/15",
    icon: HelpCircle,
  },
  "Forecast Only": {
    color: "text-[#5EEAD4]",
    bg: "bg-[#5EEAD4]/10",
    border: "border-[#5EEAD4]/30",
    icon: Eye,
  },
  "Needs Stock Count": {
    color: "text-[#F87171]",
    bg: "bg-[#F87171]/12",
    border: "border-[#F87171]/35",
    icon: Scale,
  },
};

export function StatusBadge({
  status,
  className,
}: {
  status: ProductStatus;
  className?: string;
}) {
  const meta = STATUS_META[status] ?? STATUS_META["Insufficient Data"];
  const Icon = meta.icon;
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium whitespace-nowrap",
        meta.color,
        meta.bg,
        meta.border,
        className
      )}
    >
      <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
      <span>{status}</span>
    </span>
  );
}

export function ConfidenceBadge({ confidence }: { confidence: ConfidenceTier }) {
  const styles: Record<ConfidenceTier, { label: string; cls: string }> = {
    high: {
      label: "High conf.",
      cls: "text-[#34D399] bg-[#34D399]/10 border-[#34D399]/25",
    },
    medium: {
      label: "Medium conf.",
      cls: "text-[#5EEAD4] bg-[#5EEAD4]/10 border-[#5EEAD4]/25",
    },
    low: {
      label: "Low confidence",
      cls: "text-[#FBBF24] bg-[#FBBF24]/10 border-[#FBBF24]/30",
    },
    none: {
      label: "No forecast",
      cls: "text-[#A0A6B4] bg-white/[0.05] border-white/15",
    },
  };
  const cfg = styles[confidence] ?? styles.none;
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[11px] font-medium whitespace-nowrap",
        cfg.cls
      )}
    >
      <Clock className="h-3 w-3 shrink-0" aria-hidden="true" />
      <span>{cfg.label}</span>
    </span>
  );
}
