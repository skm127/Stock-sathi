import React from "react";
import { CheckCircle2, Download, FileCheck2, XCircle } from "lucide-react";
import { api } from "@/api/client";
import { GlassCard } from "@/components/ui/GlassCard";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/StateViews";
import { cn, formatINR, formatNumber } from "@/lib/utils";
import type { TestReportResponse } from "@/types";

export function TestReportPage() {
  const [report, setReport] = React.useState<TestReportResponse | null>(null);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);

  const loadReport = React.useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.getTestReport();
      setReport(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Test report unavailable");
    } finally {
      setLoading(false);
    }
  }, []);

  React.useEffect(() => {
    loadReport();
  }, [loadReport]);

  const downloadCsv = () => {
    if (!report) return;
    const rows = [
      ["section", "id", "metric", "value"],
      ...report.files.map((f) => [
        "row_accounting",
        f.filename,
        `read=${f.rows_read};accepted=${f.accepted_count};flagged=${f.flagged_count};rejected=${f.rejected_count}`,
        f.rows_read === f.accepted_count + f.flagged_count + f.rejected_count ? "PASS" : "FAIL",
      ]),
      ...report.accuracy.per_product.map((p) => [
        "holdout_wape",
        p.product_id,
        `${p.winning_model} vs MA28`,
        `${p.model_wape ?? "N/A"} vs ${p.baseline_wape ?? "N/A"}`,
      ]),
    ];
    const blob = new Blob([rows.map((r) => r.join(",")).join("\n")], { type: "text/csv" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "stocksaathi_test_report.csv";
    a.click();
    URL.revokeObjectURL(url);
  };

  if (loading) {
    return <LoadingState message="Auditing row coverage and 30-day holdout accuracy..." />;
  }

  if (error) {
    if (error.includes("404")) {
      return (
        <EmptyState
          title="Test Report Connects in Phase 4"
          description="Once Phase 4's /test-report endpoint is enabled, every uploaded row, sales-value reconciliation, holdout WAPE, and answer-key comparison renders here."
          icon={<FileCheck2 className="h-6 w-6" />}
        />
      );
    }
    return <ErrorState message={error} onRetry={loadReport} />;
  }

  if (!report) return null;

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <p className="text-xs font-medium uppercase tracking-widest text-[#5EEAD4]">
            F8 · Auditable Proof
          </p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-[#F4F5F7]">
            System Test & Coverage Report
          </h1>
          <p className="mt-1 text-sm text-[#A0A6B4]">
            Live verification of row accounting, rupee totals, 30-day holdout WAPE, and
            planted answer-key comparison.
          </p>
        </div>

        <button
          type="button"
          onClick={downloadCsv}
          className="inline-flex items-center gap-2 rounded-xl bg-[#5EEAD4] px-4 py-2.5 text-xs font-semibold text-[#0B0D12]"
        >
          <Download className="h-3.5 w-3.5" />
          Download Test Report CSV
        </button>
      </div>

      {/* Top Verification Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <GlassCard className="p-4">
          <span className="text-xs text-[#A0A6B4]">Row Accounting</span>
          <p className="mt-1.5 flex items-center gap-2 text-lg font-semibold text-[#F4F5F7]">
            {report.row_accounting_passed ? (
              <CheckCircle2 className="h-5 w-5 text-[#34D399]" />
            ) : (
              <XCircle className="h-5 w-5 text-[#F87171]" />
            )}
            <span>{report.row_accounting_passed ? "100% Match" : "Discrepancy"}</span>
          </p>
          <span className="text-[11px] text-[#A0A6B4]">
            read = accepted + flagged + rejected
          </span>
        </GlassCard>

        <GlassCard className="p-4">
          <span className="text-xs text-[#A0A6B4]">Product Coverage</span>
          <p className="mt-1.5 text-2xl font-bold text-[#F4F5F7] tabular">
            {report.coverage.products_with_status} / {report.coverage.total_products}
          </p>
          <span className="text-[11px] text-[#A0A6B4] tabular">
            {report.coverage.products_declined_to_guess} declined (&lt;14d)
          </span>
        </GlassCard>

        <GlassCard className="p-4">
          <span className="text-xs text-[#A0A6B4]">30-Day Holdout WAPE</span>
          <p className="mt-1.5 text-2xl font-bold text-[#5EEAD4] tabular">
            {report.accuracy.overall_model_wape !== null
              ? `${(report.accuracy.overall_model_wape * 100).toFixed(1)}%`
              : "—"}
          </p>
          <span className="text-[11px] text-[#A0A6B4] tabular">
            vs.{" "}
            {report.accuracy.overall_baseline_wape !== null
              ? `${(report.accuracy.overall_baseline_wape * 100).toFixed(1)}%`
              : "—"}{" "}
            28-day MA baseline
          </span>
        </GlassCard>

        <GlassCard className="p-4">
          <span className="text-xs text-[#A0A6B4]">Expected Findings Key</span>
          <p className="mt-1.5 text-2xl font-bold text-[#F4F5F7] tabular">
            {report.expected_findings_comparison.available
              ? `${report.expected_findings_comparison.matched} / ${report.expected_findings_comparison.total}`
              : "Custom CSV"}
          </p>
          <span className="text-[11px] text-[#A0A6B4]">
            {report.expected_findings_comparison.available
              ? `${report.expected_findings_comparison.misses.length} misses`
              : "Answer key applies to sample set"}
          </span>
        </GlassCard>
      </div>

      {/* Rupee Reconciliation */}
      <GlassCard className="space-y-3 p-5">
        <h2 className="text-sm font-semibold text-[#F4F5F7]">
          Sales Value Reconciliation
        </h2>
        <div className="grid grid-cols-2 gap-4 text-xs sm:grid-cols-4 tabular">
          <div>
            <span className="block text-[#A0A6B4]">Raw File Total</span>
            <span className="mt-1 block text-base font-semibold text-[#F4F5F7]">
              {formatINR(report.sales_value_reconciliation.raw_file_sales_value)}
            </span>
          </div>
          <div>
            <span className="block text-[#A0A6B4]">Loaded Rows Total</span>
            <span className="mt-1 block text-base font-semibold text-[#5EEAD4]">
              {formatINR(report.sales_value_reconciliation.loaded_sales_value)}
            </span>
          </div>
          <div>
            <span className="block text-[#A0A6B4]">Rejected Rows Total</span>
            <span className="mt-1 block text-base font-semibold text-[#F87171]">
              {formatINR(report.sales_value_reconciliation.rejected_sales_value)}
            </span>
          </div>
          <div>
            <span className="block text-[#A0A6B4]">Qty × Price Total</span>
            <span className="mt-1 block text-base font-semibold text-[#F4F5F7]">
              {formatINR(report.sales_value_reconciliation.qty_times_price_value)}
            </span>
          </div>
        </div>
        <p className="text-xs text-[#A0A6B4]">
          {report.sales_value_reconciliation.difference_explained}
        </p>
      </GlassCard>

      {/* Answer Key Misses (if any) */}
      {report.expected_findings_comparison.available &&
      report.expected_findings_comparison.misses.length > 0 ? (
        <div className="surface-solid overflow-hidden">
          <div className="border-b border-white/10 px-5 py-3.5">
            <h2 className="text-sm font-semibold text-[#FBBF24]">
              Expected Findings Discrepancies ({report.expected_findings_comparison.misses.length})
            </h2>
          </div>
          <table className="w-full text-left text-xs">
            <thead className="bg-[#171C2B] text-[11px] uppercase text-[#A0A6B4]">
              <tr>
                <th className="px-4 py-2.5">Target</th>
                <th className="px-4 py-2.5">Check</th>
                <th className="px-4 py-2.5">Expected</th>
                <th className="px-4 py-2.5">Actual</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.06]">
              {report.expected_findings_comparison.misses.map((m, idx) => (
                <tr key={`${m.target_id}-${idx}`}>
                  <td className="px-4 py-2 font-medium text-[#F4F5F7]">{m.target_id}</td>
                  <td className="px-4 py-2 text-[#A0A6B4]">{m.check}</td>
                  <td className="px-4 py-2 text-[#34D399]">{m.expected}</td>
                  <td className="px-4 py-2 text-[#F87171]">{m.actual}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}

      {/* Holdout Accuracy Table */}
      <div className="surface-solid overflow-hidden">
        <div className="border-b border-white/10 px-5 py-3.5">
          <h2 className="text-sm font-semibold text-[#F4F5F7]">
            Per-Product 30-Day Holdout WAPE vs. Baseline
          </h2>
        </div>
        <div className="max-h-96 overflow-auto">
          <table className="w-full text-left text-xs">
            <thead className="sticky top-0 bg-[#171C2B] text-[11px] uppercase text-[#A0A6B4]">
              <tr>
                <th className="px-4 py-3">Product</th>
                <th className="px-4 py-3">Winning Model</th>
                <th className="px-4 py-3 text-right">Model WAPE</th>
                <th className="px-4 py-3 text-right">28d MA Baseline</th>
                <th className="px-4 py-3 text-right">Outcome</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.06]">
              {report.accuracy.per_product.map((p) => (
                <tr key={p.product_id} className="hover:bg-white/[0.03]">
                  <td className="px-4 py-2.5 font-medium text-[#F4F5F7]">
                    {p.product_name}{" "}
                    <span className="text-[#A0A6B4]">({p.product_id})</span>
                  </td>
                  <td className="px-4 py-2.5 text-[#5EEAD4]">{p.winning_model}</td>
                  <td className="px-4 py-2.5 text-right tabular">
                    {p.model_wape !== null ? `${formatNumber(p.model_wape * 100, 1)}%` : "—"}
                  </td>
                  <td className="px-4 py-2.5 text-right tabular">
                    {p.baseline_wape !== null
                      ? `${formatNumber(p.baseline_wape * 100, 1)}%`
                      : "—"}
                  </td>
                  <td className="px-4 py-2.5 text-right">
                    <span
                      className={cn(
                        "rounded-full border px-2 py-0.5 text-[11px]",
                        p.beat_baseline === true
                          ? "border-[#34D399]/35 bg-[#34D399]/10 text-[#34D399]"
                          : p.beat_baseline === false
                            ? "border-[#FBBF24]/35 bg-[#FBBF24]/10 text-[#FBBF24]"
                            : "border-white/15 text-[#A0A6B4]"
                      )}
                    >
                      {p.beat_baseline === true
                        ? "Beats Baseline"
                        : p.beat_baseline === false
                          ? "Baseline Won"
                          : "N/A"}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
