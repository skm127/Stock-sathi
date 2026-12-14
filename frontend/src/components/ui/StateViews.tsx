import React from "react";
import { AlertCircle, Inbox, Loader2 } from "lucide-react";
import { GlassCard } from "./GlassCard";

export function LoadingState({ message = "Loading data..." }: { message?: string }) {
  return (
    <GlassCard className="flex flex-col items-center justify-center gap-3 p-12 text-center">
      <Loader2 className="h-7 w-7 animate-spin text-[#5EEAD4]" />
      <p className="text-sm font-medium text-[#F4F5F7]">{message}</p>
      <p className="text-xs text-[#A0A6B4]">Computing deterministic metrics and forecasts</p>
    </GlassCard>
  );
}

export function EmptyState({
  title,
  description,
  action,
  icon,
}: {
  title: string;
  description: string;
  action?: React.ReactNode;
  icon?: React.ReactNode;
}) {
  return (
    <GlassCard className="flex flex-col items-center justify-center gap-4 p-12 text-center">
      <div className="flex h-12 w-12 items-center justify-center rounded-2xl border border-white/10 bg-white/[0.05] text-[#5EEAD4]">
        {icon ?? <Inbox className="h-6 w-6" />}
      </div>
      <div className="max-w-md space-y-1.5">
        <h3 className="text-base font-semibold text-[#F4F5F7]">{title}</h3>
        <p className="text-sm text-[#A0A6B4]">{description}</p>
      </div>
      {action ? <div className="pt-1">{action}</div> : null}
    </GlassCard>
  );
}

export function ErrorState({
  title = "Unable to load data",
  message,
  onRetry,
}: {
  title?: string;
  message: string;
  onRetry?: () => void;
}) {
  return (
    <GlassCard className="flex flex-col items-center justify-center gap-4 border-[#F87171]/35 bg-[#F87171]/[0.06] p-10 text-center">
      <div className="flex h-11 w-11 items-center justify-center rounded-2xl border border-[#F87171]/35 bg-[#F87171]/15 text-[#F87171]">
        <AlertCircle className="h-5 w-5" />
      </div>
      <div className="max-w-md space-y-1">
        <h3 className="text-base font-semibold text-[#F4F5F7]">{title}</h3>
        <p className="text-sm text-[#F87171]/90">{message}</p>
      </div>
      {onRetry ? (
        <button
          type="button"
          onClick={onRetry}
          className="rounded-xl border border-white/15 bg-white/[0.08] px-4 py-2 text-xs font-medium text-[#F4F5F7] transition-colors duration-150 hover:bg-white/[0.14]"
        >
          Try again
        </button>
      ) : null}
    </GlassCard>
  );
}
