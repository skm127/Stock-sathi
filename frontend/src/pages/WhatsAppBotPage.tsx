import React from "react";
import { Link } from "react-router-dom";
import {
  AlertTriangle,
  BellRing,
  Bot,
  Check,
  CheckCheck,
  CheckCircle2,
  Clock,
  ExternalLink,
  MessageSquare,
  PackageCheck,
  Send,
  ShieldCheck,
  Sparkles,
  Truck,
  XCircle,
} from "lucide-react";
import { api } from "@/api/client";
import { GlassCard } from "@/components/ui/GlassCard";
import { ErrorState, LoadingState } from "@/components/ui/StateViews";
import { useAutoSync } from "@/hooks/useAutoSync";
import { cn, formatINR, formatNumber } from "@/lib/utils";
import type { WarehouseDispatchResponse, WhatsAppBotStatus } from "@/types";

const STATUS_META: Record<
  string,
  { label: string; badgeClass: string; icon: typeof Clock }
> = {
  pending_owner_approval: {
    label: "Pending Owner Approval",
    badgeClass: "border-[#FBBF24]/40 bg-[#FBBF24]/15 text-[#FBBF24]",
    icon: Clock,
  },
  approved_pending_send: {
    label: "Approved (Queued)",
    badgeClass: "border-sky-400/40 bg-sky-400/15 text-sky-300",
    icon: Check,
  },
  sent_to_supplier: {
    label: "Sent to Supplier",
    badgeClass: "border-[#5EEAD4]/40 bg-[#5EEAD4]/15 text-[#5EEAD4]",
    icon: Send,
  },
  supplier_confirmed: {
    label: "Supplier Confirmed",
    badgeClass: "border-[#34D399]/40 bg-[#34D399]/15 text-[#34D399]",
    icon: Truck,
  },
  partial_backorder: {
    label: "Partial / Delayed",
    badgeClass: "border-orange-400/40 bg-orange-400/15 text-orange-300",
    icon: AlertTriangle,
  },
  delivered: {
    label: "Delivered (+Stock)",
    badgeClass: "border-[#34D399]/40 bg-[#34D399]/20 text-[#34D399]",
    icon: PackageCheck,
  },
  cancelled: {
    label: "Held / OOS",
    badgeClass: "border-[#F87171]/40 bg-[#F87171]/15 text-[#F87171]",
    icon: XCircle,
  },
  send_failed: {
    label: "Delivery Failed",
    badgeClass: "border-[#F87171]/40 bg-[#F87171]/15 text-[#F87171]",
    icon: AlertTriangle,
  },
};

export function WhatsAppBotPage() {
  const [status, setStatus] = React.useState<WhatsAppBotStatus | null>(null);
  const [draftPlan, setDraftPlan] = React.useState<WarehouseDispatchResponse | null>(null);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);
  const [actionBanner, setActionBanner] = React.useState<string | null>(null);
  const [actionError, setActionError] = React.useState<string | null>(null);
  const [busyAction, setBusyAction] = React.useState<string | null>(null);

  const [simRole, setSimRole] = React.useState<"owner" | "supplier">("owner");
  const [simText, setSimText] = React.useState("");
  const [sendingSim, setSendingSim] = React.useState(false);

  const loadAll = React.useCallback(async (silent = false) => {
    if (!silent) setLoading(true);
    setError(null);
    try {
      const [waRes, planRes] = await Promise.all([
        api.getWhatsAppStatus(),
        api.getWarehouseDispatch().catch(() => null),
      ]);
      setStatus(waRes);
      setDraftPlan(planRes);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load WhatsApp bot console");
    } finally {
      setLoading(false);
    }
  }, []);

  React.useEffect(() => {
    void loadAll(false);
  }, [loadAll]);

  useAutoSync(() => {
    void loadAll(true);
  });

  const handleNotifyOwner = async () => {
    setBusyAction("notify");
    setActionError(null);
    setActionBanner(null);
    try {
      const next = await api.notifyOwnerWhatsApp();
      setStatus(next);
      setActionBanner(
        `Sent approval summary card to Owner WhatsApp (${next.owner_whatsapp_phone}) via ${next.provider}.`
      );
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Could not notify owner on WhatsApp");
    } finally {
      setBusyAction(null);
    }
  };

  const handleApproveAndSend = async (dispatchId?: number) => {
    setBusyAction(dispatchId ? `send-${dispatchId}` : "send-now");
    setActionError(null);
    setActionBanner(null);
    try {
      const next = await api.sendWhatsAppDispatch(dispatchId ? { dispatch_id: dispatchId } : {});
      setStatus(next);
      setActionBanner(
        `Explicit owner approval logged — sent warehouse order to ${next.warehouse_phone} (${next.provider}).`
      );
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to send order to supplier");
    } finally {
      setBusyAction(null);
    }
  };

  const handleMarkDelivered = async (dispatchId: number) => {
    setBusyAction(`deliv-${dispatchId}`);
    setActionError(null);
    setActionBanner(null);
    try {
      const next = await api.markDispatchDelivered(dispatchId);
      setStatus(next);
      setActionBanner(`Dispatch #${dispatchId} marked delivered — received units added to live stock.`);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to receive stock");
    } finally {
      setBusyAction(null);
    }
  };

  const sendSimulatedReply = async (textBody: string, buttonId?: string) => {
    if (!status) return;
    const phone =
      simRole === "owner"
        ? status.owner_whatsapp_phone || "919811112222"
        : status.warehouse_phone || "919876543210";
    setSendingSim(true);
    setActionError(null);
    try {
      const res = await api.simulateWhatsAppInbound({
        sender_phone: phone,
        text_body: textBody,
        button_id: buttonId,
        peer_hint: simRole,
      });
      if (res.status) setStatus(res.status);
      setSimText("");
      setActionBanner(`Bot replied (${res.peer_role}): ${res.reply_text.split("\n")[0]}`);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to process reply");
    } finally {
      setSendingSim(false);
    }
  };

  if (loading && !status) {
    return <LoadingState message="Loading WhatsApp Stock Bot console..." />;
  }
  if (error || !status) {
    return <ErrorState message={error ?? "Unavailable"} onRetry={() => loadAll(false)} />;
  }

  const latestPending = status.dispatches.find((d) => d.bot_status === "pending_owner_approval");
  const latestSent = status.dispatches.find(
    (d) => d.bot_status === "sent_to_supplier" || d.bot_status === "partial_backorder"
  );

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col justify-between gap-4 lg:flex-row lg:items-center">
        <div>
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="text-2xl font-semibold tracking-tight text-[#F4F5F7]">
              WhatsApp Stock Order Bot
            </h1>
            <span
              className={cn(
                "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-medium",
                status.meta_configured
                  ? "border-[#34D399]/40 bg-[#34D399]/15 text-[#34D399]"
                  : "border-[#5EEAD4]/40 bg-[#5EEAD4]/10 text-[#5EEAD4]"
              )}
            >
              <Bot className="h-3.5 w-3.5" />
              {status.meta_configured ? "Meta Cloud API Live" : "Sandbox Bot Simulator (Offline-Ready)"}
            </span>
          </div>
          <p className="mt-1 text-xs text-[#A0A6B4]">
            Two-way approval &amp; warehouse tracking — drafts shortage + festival orders for owner review and never sends supplier orders without explicit confirmation.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={handleNotifyOwner}
            disabled={busyAction !== null || !draftPlan || draftPlan.total_items === 0}
            className="inline-flex items-center gap-1.5 rounded-xl border border-[#5EEAD4]/40 bg-[#5EEAD4]/15 px-3.5 py-2 text-xs font-semibold text-[#5EEAD4] transition-colors duration-150 hover:bg-[#5EEAD4]/25 disabled:opacity-50"
          >
            <BellRing className="h-3.5 w-3.5" />
            {busyAction === "notify" ? "Sending Card..." : "Send Approval Card to Owner"}
          </button>

          <button
            type="button"
            onClick={() => handleApproveAndSend(latestPending?.id)}
            disabled={busyAction !== null || (!latestPending && (!draftPlan || draftPlan.total_items === 0))}
            className="inline-flex items-center gap-1.5 rounded-xl bg-[#5EEAD4] px-4 py-2 text-xs font-semibold text-[#0B0D12] transition-opacity duration-150 hover:opacity-90 disabled:opacity-50"
          >
            <Send className="h-3.5 w-3.5" />
            {busyAction?.startsWith("send") ? "Sending Order..." : "Approve & Send to Warehouse"}
          </button>

          {draftPlan?.wa_me_url ? (
            <a
              href={draftPlan.wa_me_url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1.5 rounded-xl border border-white/15 bg-white/[0.05] px-3 py-2 text-xs font-medium text-[#F4F5F7] hover:bg-white/[0.1]"
            >
              <ExternalLink className="h-3.5 w-3.5" />
              Open wa.me
            </a>
          ) : null}
        </div>
      </div>

      {/* Config Strip */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-4">
        <GlassCard className="p-4">
          <span className="text-[11px] uppercase text-[#A0A6B4]">Owner WhatsApp</span>
          <p className="mt-1 text-sm font-semibold text-[#F4F5F7] tabular">
            {status.owner_whatsapp_phone || "Not configured"}
          </p>
          <Link to="/login" className="mt-1 inline-block text-[11px] text-[#5EEAD4] hover:underline">
            {status.owner_whatsapp_phone ? "Update Store Setup →" : "Add Number in Setup →"}
          </Link>
        </GlassCard>

        <GlassCard className="p-4">
          <span className="text-[11px] uppercase text-[#A0A6B4]">Warehouse / Supplier</span>
          <p className="mt-1 text-sm font-semibold text-[#F4F5F7] tabular">
            {status.warehouse_phone || "Not configured"}
          </p>
          <span className="text-[11px] text-[#A0A6B4]">Receives approved POs only</span>
        </GlassCard>

        <GlassCard className="p-4">
          <span className="text-[11px] uppercase text-[#A0A6B4]">Current Draft Queue</span>
          <p className="mt-1 text-sm font-semibold text-[#5EEAD4] tabular">
            {draftPlan ? `${draftPlan.total_boxes} Boxes · ${formatINR(draftPlan.total_cost)}` : "No draft"}
          </p>
          <span className="text-[11px] text-[#A0A6B4] tabular">
            {draftPlan ? `${draftPlan.total_items} SKUs · ETA by ${draftPlan.earliest_delivery_date}` : "Load CSV data first"}
          </span>
        </GlassCard>

        <GlassCard className="p-4">
          <span className="text-[11px] uppercase text-[#A0A6B4]">Safety Policy</span>
          <div className="mt-1 flex items-center gap-1.5 text-sm font-semibold text-[#34D399]">
            <ShieldCheck className="h-4 w-4" />
            <span>Owner-Locked ({status.bot_language.toUpperCase()})</span>
          </div>
          <span className="text-[11px] text-[#A0A6B4]">Auto-send disabled by rule</span>
        </GlassCard>
      </div>

      {actionBanner ? (
        <div className="flex items-center gap-2 rounded-xl border border-[#34D399]/35 bg-[#34D399]/10 px-4 py-2.5 text-xs text-[#34D399]">
          <CheckCircle2 className="h-4 w-4 shrink-0" />
          <span>{actionBanner}</span>
        </div>
      ) : null}

      {actionError ? (
        <div className="flex items-center justify-between gap-2 rounded-xl border border-[#F87171]/35 bg-[#F87171]/10 px-4 py-2.5 text-xs text-[#F87171]">
          <span className="flex items-center gap-2">
            <AlertTriangle className="h-4 w-4 shrink-0" />
            {actionError}
          </span>
          <Link to="/login" className="shrink-0 underline">
            Configure Phones →
          </Link>
        </div>
      ) : null}

      {/* Dispatch Pipeline Table */}
      <div className="surface-solid overflow-hidden">
        <div className="flex items-center justify-between border-b border-white/10 px-5 py-3.5">
          <div className="flex items-center gap-2">
            <Truck className="h-4 w-4 text-[#5EEAD4]" />
            <h2 className="text-sm font-semibold text-[#F4F5F7]">
              Dispatch &amp; Supplier Confirmation Pipeline ({status.dispatches.length})
            </h2>
          </div>
          <span className="text-[11px] text-[#A0A6B4]">
            Tracks approvals, Meta `wamid`, ETA, and stock receipt
          </span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-white/10 bg-[#171C2B] text-[11px] uppercase text-[#A0A6B4]">
              <tr>
                <th className="px-4 py-3">Dispatch</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3 text-right">Order</th>
                <th className="px-4 py-3">ETA / Notes</th>
                <th className="px-4 py-3">Message ID</th>
                <th className="px-4 py-3 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.06]">
              {status.dispatches.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-8 text-center text-[#A0A6B4]">
                    No WhatsApp dispatches yet. Click &ldquo;Send Approval Card to Owner&rdquo; or &ldquo;Approve &amp; Send to Warehouse&rdquo; above.
                  </td>
                </tr>
              ) : (
                status.dispatches.map((d) => {
                  const meta = STATUS_META[d.bot_status] ?? STATUS_META.approved_pending_send;
                  const StatusIcon = meta.icon;
                  return (
                    <tr key={d.id} className="hover:bg-white/[0.03]">
                      <td className="px-4 py-3">
                        <span className="font-semibold text-[#F4F5F7] tabular">#{d.id}</span>
                        <span className="block text-[11px] text-[#A0A6B4]">
                          via {d.approval_channel === "whatsapp_owner" ? "WhatsApp Reply" : "Web UI"}
                        </span>
                      </td>
                      <td className="px-4 py-3">
                        <span
                          className={cn(
                            "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-medium",
                            meta.badgeClass
                          )}
                        >
                          <StatusIcon className="h-3 w-3" />
                          {meta.label}
                        </span>
                      </td>
                      <td className="px-4 py-3 text-right tabular">
                        <span className="font-semibold text-[#F4F5F7]">{d.total_boxes} Boxes</span>
                        <span className="block text-[11px] text-[#5EEAD4]">
                          {formatINR(d.total_cost)}
                        </span>
                      </td>
                      <td className="max-w-xs px-4 py-3 text-[11px] text-[#A0A6B4]">
                        {d.supplier_eta_date ? (
                          <span className="block font-medium text-[#34D399] tabular">
                            ETA: {d.supplier_eta_date}
                          </span>
                        ) : null}
                        <span className="line-clamp-2">{d.supplier_notes || "Awaiting update"}</span>
                      </td>
                      <td className="px-4 py-3 font-mono text-[11px] text-[#A0A6B4]">
                        {d.wa_message_id ?? "—"}
                      </td>
                      <td className="px-4 py-3 text-right">
                        {d.bot_status === "pending_owner_approval" ? (
                          <button
                            type="button"
                            onClick={() => handleApproveAndSend(d.id)}
                            disabled={busyAction !== null}
                            className="rounded-lg bg-[#5EEAD4] px-3 py-1.5 text-[11px] font-semibold text-[#0B0D12]"
                          >
                            Approve &amp; Send
                          </button>
                        ) : d.bot_status === "sent_to_supplier" ||
                          d.bot_status === "supplier_confirmed" ||
                          d.bot_status === "partial_backorder" ? (
                          <button
                            type="button"
                            onClick={() => handleMarkDelivered(d.id)}
                            disabled={busyAction !== null}
                            className="rounded-lg border border-[#34D399]/40 bg-[#34D399]/15 px-3 py-1.5 text-[11px] font-semibold text-[#34D399] hover:bg-[#34D399]/25"
                          >
                            Mark Received (+Stock)
                          </button>
                        ) : (
                          <span className="text-[11px] text-[#A0A6B4]">Completed</span>
                        )}
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Live Two-Way Thread + Sandbox Reply Tester */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        {/* Conversation Log */}
        <GlassCard className="flex flex-col space-y-3 p-5 lg:col-span-7">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <MessageSquare className="h-4 w-4 text-[#5EEAD4]" />
              <h2 className="text-sm font-semibold text-[#F4F5F7]">
                Two-Way Bot Conversation Log ({status.messages.length})
              </h2>
            </div>
            <span className="text-[11px] text-[#A0A6B4]">Newest messages at bottom</span>
          </div>

          <div className="max-h-96 space-y-2.5 overflow-y-auto rounded-xl border border-white/10 bg-[#0B0D12] p-3.5">
            {status.messages.length === 0 ? (
              <p className="py-10 text-center text-xs text-[#A0A6B4]">
                No WhatsApp messages logged yet. Send an approval card to Owner or simulate a command on the right.
              </p>
            ) : (
              status.messages.map((msg) => {
                const isOutbound = msg.direction === "outbound";
                return (
                  <div
                    key={msg.id}
                    className={cn(
                      "flex flex-col gap-1 rounded-xl border px-3.5 py-2.5 text-xs",
                      isOutbound
                        ? "ml-6 border-[#5EEAD4]/25 bg-[#5EEAD4]/[0.07]"
                        : "mr-6 border-white/10 bg-white/[0.04]"
                    )}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2 text-[10px]">
                      <span className="font-semibold uppercase tracking-wide text-[#5EEAD4]">
                        {isOutbound ? `Bot → ${msg.peer_role}` : `${msg.peer_role} → Bot`} ({msg.phone})
                      </span>
                      <span className="inline-flex items-center gap-1 text-[#A0A6B4] tabular">
                        {msg.delivery_status === "read" || msg.delivery_status === "received" ? (
                          <CheckCheck className="h-3 w-3 text-[#34D399]" />
                        ) : (
                          <Check className="h-3 w-3 text-[#A0A6B4]" />
                        )}
                        {msg.delivery_status} · {new Date(msg.created_at).toLocaleTimeString()}
                      </span>
                    </div>
                    <pre className="whitespace-pre-wrap font-sans text-xs leading-relaxed text-[#F4F5F7]">
                      {msg.body_text}
                    </pre>
                  </div>
                );
              })
            )}
          </div>
        </GlassCard>

        {/* Interactive Reply Tester */}
        <GlassCard className="space-y-4 p-5 lg:col-span-5">
          <div className="flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-[#5EEAD4]" />
            <h2 className="text-sm font-semibold text-[#F4F5F7]">
              Simulate Two-Way WhatsApp Reply
            </h2>
          </div>
          <p className="text-xs text-[#A0A6B4]">
            Runs incoming messages through the exact webhook parser (`POST /whatsapp/webhook` logic) so you can test owner commands and supplier confirmations cleanly.
          </p>

          <div className="grid grid-cols-2 gap-2 rounded-xl border border-white/10 bg-[#0B0D12] p-1 text-xs">
            <button
              type="button"
              onClick={() => setSimRole("owner")}
              className={cn(
                "rounded-lg py-2 font-semibold transition-colors duration-150",
                simRole === "owner" ? "bg-[#5EEAD4] text-[#0B0D12]" : "text-[#A0A6B4]"
              )}
            >
              Reply as Owner
            </button>
            <button
              type="button"
              onClick={() => setSimRole("supplier")}
              className={cn(
                "rounded-lg py-2 font-semibold transition-colors duration-150",
                simRole === "supplier" ? "bg-[#34D399] text-[#0B0D12]" : "text-[#A0A6B4]"
              )}
            >
              Reply as Supplier
            </button>
          </div>

          <div className="space-y-2">
            <span className="block text-[11px] font-medium uppercase text-[#A0A6B4]">
              One-Tap Quick Replies
            </span>
            {simRole === "owner" ? (
              <div className="flex flex-wrap gap-1.5">
                {[
                  {
                    label: "Approve Pending",
                    text: latestPending ? `APPROVE ${latestPending.id}` : "APPROVE",
                    btn: latestPending ? `APPROVE:${latestPending.id}` : undefined,
                  },
                  { label: "CRITICAL Stock", text: "CRITICAL" },
                  { label: "BUY 15000", text: "BUY 15000" },
                  { label: "CHECK P001", text: "CHECK P001" },
                  { label: "DUES", text: "DUES" },
                  {
                    label: "HOLD",
                    text: latestPending ? `HOLD ${latestPending.id}` : "HOLD",
                    btn: latestPending ? `HOLD:${latestPending.id}` : undefined,
                  },
                ].map((q) => (
                  <button
                    key={q.label}
                    type="button"
                    disabled={sendingSim}
                    onClick={() => sendSimulatedReply(q.text, q.btn)}
                    className="rounded-lg border border-white/15 bg-white/[0.05] px-2.5 py-1.5 text-[11px] font-medium text-[#F4F5F7] hover:border-[#5EEAD4]/40 hover:text-[#5EEAD4]"
                  >
                    {q.label}
                  </button>
                ))}
              </div>
            ) : (
              <div className="flex flex-wrap gap-1.5">
                {[
                  {
                    label: "Confirm Dispatch (ETA 2026-12-18)",
                    text: "Confirmed Dispatching full order ETA 2026-12-18",
                    btn: latestSent ? `SUP_CONFIRM:${latestSent.id}` : undefined,
                  },
                  {
                    label: "Partial / Delayed",
                    text: "Partial stock ready, 2 boxes delayed until 2026-12-20",
                    btn: latestSent ? `SUP_DELAY:${latestSent.id}` : undefined,
                  },
                  {
                    label: "Out of Stock",
                    text: "Out of stock this week",
                    btn: latestSent ? `SUP_OOS:${latestSent.id}` : undefined,
                  },
                ].map((q) => (
                  <button
                    key={q.label}
                    type="button"
                    disabled={sendingSim}
                    onClick={() => sendSimulatedReply(q.text, q.btn)}
                    className="rounded-lg border border-white/15 bg-white/[0.05] px-2.5 py-1.5 text-[11px] font-medium text-[#F4F5F7] hover:border-[#34D399]/40 hover:text-[#34D399]"
                  >
                    {q.label}
                  </button>
                ))}
              </div>
            )}
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (!simText.trim()) return;
              void sendSimulatedReply(simText.trim());
            }}
            className="flex gap-2"
          >
            <input
              value={simText}
              onChange={(e) => setSimText(e.target.value)}
              placeholder={
                simRole === "owner"
                  ? "Type command (e.g. BUY 20000, CHECK Rice)..."
                  : "Type supplier reply (e.g. Confirm ETA 2026-12-19)..."
              }
              className="flex-1 rounded-xl border border-white/15 bg-[#0B0D12] px-3 py-2 text-xs text-[#F4F5F7] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5EEAD4]"
            />
            <button
              type="submit"
              disabled={sendingSim || !simText.trim()}
              className="inline-flex items-center gap-1.5 rounded-xl bg-[#5EEAD4] px-3.5 py-2 text-xs font-semibold text-[#0B0D12] disabled:opacity-50"
            >
              <Send className="h-3.5 w-3.5" />
              Send
            </button>
          </form>

          {formatNumber(status.messages.length, 0) !== "0" ? (
            <p className="text-[11px] text-[#A0A6B4]">
              Meta Webhook Endpoint: <code className="text-[#F4F5F7]">/api/whatsapp/webhook</code>
            </p>
          ) : null}
        </GlassCard>
      </div>
    </div>
  );
}
