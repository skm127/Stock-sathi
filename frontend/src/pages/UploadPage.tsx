import React from "react";
import { useNavigate } from "react-router-dom";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Database,
  FileWarning,
  Loader2,
  RotateCcw,
  ShieldAlert,
  Sparkles,
  XCircle,
} from "lucide-react";
import { api } from "@/api/client";
import { FileDropzone } from "@/components/ui/FileDropzone";
import { GlassCard } from "@/components/ui/GlassCard";
import { cn, formatINR, formatNumber } from "@/lib/utils";
import type { FileType, InspectFileResult, QualityReport } from "@/types";

export function UploadPage({
  quality,
  onDatasetLoaded,
}: {
  quality: QualityReport | null;
  onDatasetLoaded: (report: QualityReport) => void;
}) {
  const navigate = useNavigate();
  const [files, setFiles] = React.useState<Partial<Record<FileType, File>>>({});
  const [inspections, setInspections] = React.useState<Record<string, InspectFileResult>>({});
  const [mappings, setMappings] = React.useState<
    Partial<Record<FileType, Record<string, string | null>>>
  >({});
  const [inspecting, setInspecting] = React.useState(false);
  const [uploading, setUploading] = React.useState(false);
  const [loadingSample, setLoadingSample] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [issueFilter, setIssueFilter] = React.useState<"all" | "flagged" | "rejected">("all");

  const handleFileChange = async (fileType: FileType, file: File | null) => {
    const nextFiles: Partial<Record<FileType, File>> = { ...files };
    if (file) {
      nextFiles[fileType] = file;
    } else {
      delete nextFiles[fileType];
    }
    setFiles(nextFiles);
    setError(null);

    if (!file) {
      setInspections((prev) => {
        const copy = { ...prev };
        delete copy[fileType];
        return copy;
      });
      setMappings((prev) => {
        const copy = { ...prev };
        delete copy[fileType];
        return copy;
      });
      return;
    }

    setInspecting(true);
    try {
      const res = await api.inspectUpload({ [fileType]: file });
      const info = res.files[0];
      if (info) {
        setInspections((prev) => ({ ...prev, [fileType]: info }));
        setMappings((prev) => ({ ...prev, [fileType]: info.suggested_mapping }));
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not inspect CSV headers");
    } finally {
      setInspecting(false);
    }
  };

  const handleMappingChange = (fileType: FileType, canonical: string, header: string) => {
    setMappings((prev) => ({
      ...prev,
      [fileType]: {
        ...(prev[fileType] ?? {}),
        [canonical]: header || null,
      },
    }));
  };

  const handleUploadSubmit = async () => {
    if (!files.sales && !files.inventory && !files.products) {
      setError("Attach at least sales.csv (or load the Sample Grocery Dataset) to begin.");
      return;
    }
    setUploading(true);
    setError(null);
    try {
      const report = await api.uploadFiles(files, mappings);
      onDatasetLoaded(report);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setUploading(false);
    }
  };

  const handleLoadSample = async () => {
    setLoadingSample(true);
    setError(null);
    try {
      const report = await api.loadSampleDataset();
      onDatasetLoaded(report);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load sample dataset");
    } finally {
      setLoadingSample(false);
    }
  };

  const handleReset = () => {
    setFiles({});
    setInspections({});
    setMappings({});
    setError(null);
  };

  const attachedCount = Object.keys(files).length;
  const inspectionList = Object.values(inspections);
  const filteredIssues = (quality?.issues ?? []).filter((item) =>
    issueFilter === "all" ? true : item.disposition === issueFilter
  );

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <p className="text-xs font-medium uppercase tracking-widest text-[#5EEAD4]">
            Step 1 · Data Ingestion & Audit
          </p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-[#F4F5F7]">
            Upload Shop CSVs & Column Mapping
          </h1>
          <p className="mt-1 text-sm text-[#A0A6B4]">
            Every row is tracked as accepted, flagged, or rejected. Upload just{" "}
            <code className="rounded bg-white/10 px-1.5 py-0.5 text-xs text-[#F4F5F7]">
              sales.csv
            </code>{" "}
            for demand patterns, or add inventory and products for purchase decisions.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          {attachedCount > 0 ? (
            <button
              type="button"
              onClick={handleReset}
              className="inline-flex items-center gap-1.5 rounded-xl border border-white/15 bg-white/[0.05] px-3.5 py-2.5 text-xs font-medium text-[#F4F5F7] transition-colors duration-150 hover:bg-white/[0.1]"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              Reset
            </button>
          ) : null}

          <button
            type="button"
            disabled={loadingSample || uploading}
            onClick={handleLoadSample}
            className="inline-flex items-center gap-2 rounded-xl bg-[#5EEAD4] px-4 py-2.5 text-xs font-semibold text-[#0B0D12] transition-opacity duration-150 hover:opacity-90 disabled:opacity-50"
          >
            {loadingSample ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <Sparkles className="h-3.5 w-3.5" />
            )}
            Load Sample Grocery Dataset (50 SKUs)
          </button>
        </div>
      </div>

      {error ? (
        <GlassCard className="flex items-start gap-3 border-[#F87171]/40 bg-[#F87171]/10 p-4 text-sm text-[#F87171]">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
          <div>
            <p className="font-medium">Upload Error</p>
            <p className="mt-0.5 text-xs text-[#F87171]/90">{error}</p>
          </div>
        </GlassCard>
      ) : null}

      {/* Three Drag & Drop Zones */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        <FileDropzone
          title="1. sales.csv"
          requiredTag="Required"
          subtitle="date, product_id, quantity, selling_price, sales_value"
          file={files.sales ?? null}
          onFileSelect={(f) => handleFileChange("sales", f)}
        />
        <FileDropzone
          title="2. inventory.csv"
          requiredTag="For Stock Advice"
          subtitle="product_id, current_stock, reorder_level, unit_cost, lead_time_days"
          file={files.inventory ?? null}
          onFileSelect={(f) => handleFileChange("inventory", f)}
        />
        <FileDropzone
          title="3. products.csv"
          requiredTag="Catalog"
          subtitle="product_id, product_name, category, pack_size, launch_date"
          file={files.products ?? null}
          onFileSelect={(f) => handleFileChange("products", f)}
        />
      </div>

      {/* Interactive Column Matching */}
      {inspecting ? (
        <GlassCard className="flex items-center gap-3 p-5 text-sm text-[#A0A6B4]">
          <Loader2 className="h-4 w-4 animate-spin text-[#5EEAD4]" />
          <span>Inspecting CSV headers and auto-matching columns...</span>
        </GlassCard>
      ) : null}

      {inspectionList.length > 0 ? (
        <GlassCard className="space-y-5 p-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold text-[#F4F5F7]">
                Column Mapping Review
              </h2>
              <p className="text-xs text-[#A0A6B4]">
                Renamed columns are auto-detected. Adjust any dropdown before validating.
              </p>
            </div>
            <button
              type="button"
              disabled={uploading}
              onClick={handleUploadSubmit}
              className="inline-flex items-center gap-2 rounded-xl bg-[#5EEAD4] px-5 py-2.5 text-xs font-semibold text-[#0B0D12] transition-opacity duration-150 hover:opacity-90 disabled:opacity-50"
            >
              {uploading ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <Database className="h-3.5 w-3.5" />
              )}
              Validate & Compute Forecasts
            </button>
          </div>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
            {inspectionList.map((info) => {
              const currentMap = mappings[info.file_type] ?? info.suggested_mapping;
              const missingReq = info.required_columns.filter((c) => !currentMap[c]);
              return (
                <div
                  key={info.file_type}
                  className="surface-solid space-y-3 p-4"
                >
                  <div className="flex items-center justify-between">
                    <span className="text-sm font-semibold text-[#F4F5F7]">
                      {info.filename}
                    </span>
                    <span className="text-[11px] text-[#A0A6B4] tabular">
                      {info.row_preview_count} preview rows
                    </span>
                  </div>

                  {info.is_empty ? (
                    <p className="rounded-lg border border-[#F87171]/35 bg-[#F87171]/10 p-2.5 text-xs text-[#F87171]">
                      File is empty or has no data rows. It will be blocked.
                    </p>
                  ) : null}

                  {missingReq.length > 0 && !info.is_empty ? (
                    <p className="rounded-lg border border-[#FBBF24]/35 bg-[#FBBF24]/10 p-2.5 text-xs text-[#FBBF24]">
                      Map required column(s): {missingReq.join(", ")}
                    </p>
                  ) : null}

                  <div className="space-y-2">
                    {[...info.required_columns, ...info.optional_columns].map((canon) => {
                      const isReq = info.required_columns.includes(canon);
                      const mappedVal = currentMap[canon] ?? "";
                      return (
                        <div
                          key={canon}
                          className="flex items-center justify-between gap-2 text-xs"
                        >
                          <span className="flex items-center gap-1.5 text-[#A0A6B4]">
                            <span className="font-medium text-[#F4F5F7]">{canon}</span>
                            {isReq ? (
                              <span className="text-[#F87171]">*</span>
                            ) : (
                              <span className="text-[10px] text-[#A0A6B4]/70">(opt)</span>
                            )}
                          </span>
                          <select
                            value={mappedVal}
                            onChange={(e) =>
                              handleMappingChange(info.file_type, canon, e.target.value)
                            }
                            className="w-40 rounded-lg border border-white/15 bg-[#0B0D12] px-2.5 py-1.5 text-xs text-[#F4F5F7] focus:border-[#5EEAD4] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5EEAD4]"
                          >
                            <option value="">— Unmapped —</option>
                            {info.headers.map((h) => (
                              <option key={h} value={h}>
                                {h}
                              </option>
                            ))}
                          </select>
                        </div>
                      );
                    })}
                  </div>
                </div>
              );
            })}
          </div>
        </GlassCard>
      ) : null}

      {/* Data Health Report */}
      {quality && quality.dataset_id ? (
        <div className="space-y-4">
          <GlassCard className="p-5">
            <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
              <div className="flex items-center gap-4">
                <div className="flex h-14 w-14 flex-col items-center justify-center rounded-2xl border border-[#5EEAD4]/35 bg-[#5EEAD4]/10">
                  <span className="text-lg font-bold text-[#5EEAD4] tabular">
                    {formatNumber(quality.health_score, 0)}%
                  </span>
                  <span className="text-[9px] uppercase tracking-wider text-[#A0A6B4]">
                    Health
                  </span>
                </div>
                <div>
                  <h2 className="text-base font-semibold text-[#F4F5F7]">
                    Data Health Report · {quality.dataset_name}
                  </h2>
                  <p className="mt-0.5 text-xs text-[#A0A6B4]">
                    Snapshot date: {quality.last_sales_date ?? "N/A"} ·{" "}
                    {quality.has_inventory
                      ? "Full stock advice enabled"
                      : "Sales-only mode (stock advice disabled)"}
                  </p>
                </div>
              </div>

              <button
                type="button"
                onClick={() => navigate("/")}
                className="inline-flex items-center gap-2 rounded-xl bg-[#5EEAD4] px-4 py-2.5 text-xs font-semibold text-[#0B0D12] transition-opacity duration-150 hover:opacity-90"
              >
                Open Today&apos;s Action List
                <ArrowRight className="h-3.5 w-3.5" />
              </button>
            </div>

            {/* Unknown Products Alert */}
            {quality.unknown_products.length > 0 ? (
              <div className="mt-4 flex items-start gap-3 rounded-xl border border-[#FBBF24]/30 bg-[#FBBF24]/10 p-3.5 text-xs text-[#FBBF24]">
                <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" />
                <div>
                  <span className="font-semibold">
                    Unknown Product ID(s) in sales.csv:{" "}
                    {quality.unknown_products.join(", ")}
                  </span>
                  <p className="mt-0.5 text-[#FBBF24]/85">
                    Rows were kept and flagged. Add product details in products.csv or Stock
                    Management to include unit costs and pack sizes.
                  </p>
                </div>
              </div>
            ) : null}

            {/* Per-File Audit Cards */}
            <div className="mt-5 grid grid-cols-1 gap-4 lg:grid-cols-3">
              {quality.files.map((f) => {
                const sumMatches =
                  f.rows_read ===
                  f.accepted_count + f.flagged_count + f.rejected_count;
                return (
                  <div key={f.batch_id} className="surface-solid space-y-3 p-4">
                    <div className="flex items-center justify-between">
                      <span className="text-sm font-semibold text-[#F4F5F7]">
                        {f.filename}
                      </span>
                      {f.status === "blocked" ? (
                        <span className="inline-flex items-center gap-1 rounded-full border border-[#F87171]/35 bg-[#F87171]/10 px-2 py-0.5 text-[11px] font-medium text-[#F87171]">
                          <XCircle className="h-3 w-3" /> Blocked
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 rounded-full border border-[#34D399]/35 bg-[#34D399]/10 px-2 py-0.5 text-[11px] font-medium text-[#34D399]">
                          <CheckCircle2 className="h-3 w-3" /> Loaded
                        </span>
                      )}
                    </div>

                    {f.block_reason ? (
                      <p className="rounded-lg border border-[#F87171]/30 bg-[#F87171]/10 p-2.5 text-xs text-[#F87171]">
                        {f.block_reason}
                      </p>
                    ) : (
                      <>
                        <div className="grid grid-cols-4 gap-2 text-center text-xs tabular">
                          <div className="rounded-lg bg-white/[0.04] p-2">
                            <span className="block text-[10px] text-[#A0A6B4]">Read</span>
                            <span className="font-semibold text-[#F4F5F7]">
                              {formatNumber(f.rows_read, 0)}
                            </span>
                          </div>
                          <div className="rounded-lg bg-[#34D399]/10 p-2">
                            <span className="block text-[10px] text-[#34D399]">Accepted</span>
                            <span className="font-semibold text-[#34D399]">
                              {formatNumber(f.accepted_count, 0)}
                            </span>
                          </div>
                          <div className="rounded-lg bg-[#FBBF24]/10 p-2">
                            <span className="block text-[10px] text-[#FBBF24]">Flagged</span>
                            <span className="font-semibold text-[#FBBF24]">
                              {formatNumber(f.flagged_count, 0)}
                            </span>
                          </div>
                          <div className="rounded-lg bg-[#F87171]/10 p-2">
                            <span className="block text-[10px] text-[#F87171]">Rejected</span>
                            <span className="font-semibold text-[#F87171]">
                              {formatNumber(f.rejected_count, 0)}
                            </span>
                          </div>
                        </div>

                        <div className="flex items-center justify-between text-[11px] text-[#A0A6B4] tabular">
                          <span>Row accounting:</span>
                          <span className={sumMatches ? "text-[#34D399]" : "text-[#F87171]"}>
                            {sumMatches
                              ? `${f.rows_read} = ${f.accepted_count} + ${f.flagged_count} + ${f.rejected_count}`
                              : "Mismatch"}
                          </span>
                        </div>

                        {f.file_type === "sales" ? (
                          <div className="space-y-1 border-t border-white/10 pt-2 text-[11px] text-[#A0A6B4] tabular">
                            <div className="flex justify-between">
                              <span>Raw file sales value</span>
                              <span className="text-[#F4F5F7]">
                                {formatINR(f.raw_sales_value)}
                              </span>
                            </div>
                            <div className="flex justify-between">
                              <span>Loaded sales value</span>
                              <span className="text-[#5EEAD4]">
                                {formatINR(f.loaded_sales_value)}
                              </span>
                            </div>
                            <div className="flex justify-between">
                              <span>Rejected rows value</span>
                              <span className="text-[#F87171]">
                                {formatINR(f.rejected_sales_value)}
                              </span>
                            </div>
                          </div>
                        ) : null}
                      </>
                    )}
                  </div>
                );
              })}
            </div>
          </GlassCard>

          {/* Row-Level Issues Table */}
          {quality.issues.length > 0 ? (
            <div className="surface-solid overflow-hidden">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-white/10 px-5 py-4">
                <div className="flex items-center gap-2">
                  <FileWarning className="h-4 w-4 text-[#FBBF24]" />
                  <h3 className="text-sm font-semibold text-[#F4F5F7]">
                    Flagged & Rejected Row Log ({filteredIssues.length})
                  </h3>
                </div>
                <div className="flex items-center gap-1 rounded-xl bg-black/40 p-1 text-xs">
                  {(["all", "flagged", "rejected"] as const).map((tab) => (
                    <button
                      key={tab}
                      type="button"
                      onClick={() => setIssueFilter(tab)}
                      className={cn(
                        "rounded-lg px-3 py-1 capitalize transition-colors duration-150",
                        issueFilter === tab
                          ? "bg-[#5EEAD4] font-semibold text-[#0B0D12]"
                          : "text-[#A0A6B4] hover:text-[#F4F5F7]"
                      )}
                    >
                      {tab}
                    </button>
                  ))}
                </div>
              </div>

              <div className="max-h-96 overflow-auto">
                <table className="w-full text-left text-xs">
                  <thead className="sticky top-0 bg-[#171C2B] text-[11px] uppercase tracking-wider text-[#A0A6B4]">
                    <tr>
                      <th className="px-4 py-3">File</th>
                      <th className="px-4 py-3">Row</th>
                      <th className="px-4 py-3">Action</th>
                      <th className="px-4 py-3">Reason</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-white/[0.06]">
                    {filteredIssues.slice(0, 150).map((issue) => (
                      <tr key={issue.id} className="hover:bg-white/[0.03]">
                        <td className="px-4 py-2.5 font-medium text-[#F4F5F7]">
                          {issue.file_type}.csv
                        </td>
                        <td className="px-4 py-2.5 text-[#A0A6B4] tabular">
                          #{issue.row_number}
                        </td>
                        <td className="px-4 py-2.5">
                          <span
                            className={cn(
                              "inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-medium capitalize",
                              issue.disposition === "rejected"
                                ? "border-[#F87171]/35 bg-[#F87171]/10 text-[#F87171]"
                                : "border-[#FBBF24]/35 bg-[#FBBF24]/10 text-[#FBBF24]"
                            )}
                          >
                            {issue.disposition}
                          </span>
                        </td>
                        <td className="px-4 py-2.5 text-[#A0A6B4]">{issue.reason}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
