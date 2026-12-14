import * as React from "react";
import { ArrowUpIcon, CheckIcon, FileSpreadsheet, XIcon } from "lucide-react";
import { cn } from "@/lib/utils";

export interface FileDropzoneProps {
  title: string;
  subtitle: string;
  requiredTag?: string;
  file: File | null;
  onFileSelect: (file: File | null) => void;
  accept?: string;
  disabled?: boolean;
  className?: string;
}

function formatBytes(b: number): string {
  if (b < 1024) return `${b} B`;
  if (b < 1024 ** 2) return `${(b / 1024).toFixed(0)} KB`;
  return `${(b / 1024 ** 2).toFixed(1)} MB`;
}

function matchesCsv(accept: string, name: string, type: string): boolean {
  return accept.split(",").some((raw) => {
    const a = raw.trim().toLowerCase();
    if (!a) return false;
    if (a.startsWith(".")) return name.toLowerCase().endsWith(a);
    return type.toLowerCase() === a;
  });
}

/**
 * Adapted from 21st.dev File Dropzone (#47199) to StockSaathi glass & Mint (#5EEAD4) tokens.
 */
export function FileDropzone({
  title,
  subtitle,
  requiredTag,
  file,
  onFileSelect,
  accept = ".csv,text/csv",
  disabled = false,
  className,
}: FileDropzoneProps) {
  const inputRef = React.useRef<HTMLInputElement>(null);
  const depth = React.useRef(0);
  const [drag, setDrag] = React.useState<"idle" | "accept" | "reject">("idle");
  const [error, setError] = React.useState<string | null>(null);
  const [announce, setAnnounce] = React.useState("");
  const id = React.useId();

  const handleIncoming = (list: FileList | File[]) => {
    const candidate = Array.from(list)[0];
    if (!candidate) return;
    if (!matchesCsv(accept, candidate.name, candidate.type)) {
      setError("Only .csv files are accepted");
      setAnnounce(`${candidate.name} rejected: only CSV files allowed`);
      return;
    }
    setError(null);
    onFileSelect(candidate);
    setAnnounce(`${candidate.name} selected`);
  };

  const openPicker = () => {
    if (!disabled) inputRef.current?.click();
  };

  const dragKind = (e: React.DragEvent): "accept" | "reject" => {
    const items = Array.from(e.dataTransfer.items ?? []).filter((i) => i.kind === "file");
    if (!items.length) return "accept";
    if (items.length > 1) return "reject";
    return items.every((i) => !i.type || i.type.includes("csv") || i.type === "text/plain" || i.type === "application/vnd.ms-excel")
      ? "accept"
      : "reject";
  };

  const over = drag !== "idle";
  const reject = drag === "reject";

  return (
    <div className={cn("w-full", className)}>
      <input
        id={id}
        ref={inputRef}
        type="file"
        accept={accept}
        disabled={disabled}
        className="sr-only"
        tabIndex={-1}
        onChange={(e) => {
          if (e.target.files?.length) handleIncoming(e.target.files);
          e.target.value = "";
        }}
      />

      <div
        role="button"
        tabIndex={disabled ? -1 : 0}
        aria-disabled={disabled || undefined}
        aria-describedby={`${id}-hint`}
        onClick={openPicker}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            openPicker();
          }
        }}
        onDragEnter={(e) => {
          e.preventDefault();
          if (disabled) return;
          depth.current += 1;
          setDrag(dragKind(e));
        }}
        onDragOver={(e) => {
          e.preventDefault();
          e.dataTransfer.dropEffect = reject || disabled ? "none" : "copy";
        }}
        onDragLeave={() => {
          depth.current = Math.max(0, depth.current - 1);
          if (depth.current === 0) setDrag("idle");
        }}
        onDrop={(e) => {
          e.preventDefault();
          depth.current = 0;
          setDrag("idle");
          if (!disabled && e.dataTransfer.files?.length) {
            handleIncoming(e.dataTransfer.files);
          }
        }}
        className={cn(
          "group/drop relative isolate flex cursor-pointer flex-col items-center justify-center gap-3 overflow-hidden rounded-2xl px-5 py-7 text-center focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5EEAD4] focus-visible:ring-offset-2 focus-visible:ring-offset-[#0B0D12] transition-colors duration-150",
          "bg-white/[0.04] backdrop-blur-md",
          !over && !file && "hover:bg-white/[0.07]",
          over && !reject && "bg-[#5EEAD4]/[0.10]",
          reject && "bg-[#F87171]/[0.08]",
          file && !over && "bg-[#5EEAD4]/[0.05]",
          disabled && "pointer-events-none opacity-50"
        )}
      >
        <svg
          aria-hidden="true"
          className="pointer-events-none absolute inset-[0.5px] size-[calc(100%-1px)] overflow-visible"
        >
          <rect
            width="100%"
            height="100%"
            rx="15.5"
            fill="none"
            strokeWidth="1.25"
            strokeDasharray={file && !over ? undefined : "6 5"}
            className={cn(
              "transition-colors duration-150",
              reject || error
                ? "stroke-[#F87171]"
                : over || file
                  ? "stroke-[#5EEAD4]/70"
                  : "stroke-white/20 group-hover/drop:stroke-white/35",
              over && !reject && "animate-[dash-march_0.6s_linear_infinite]"
            )}
          />
        </svg>

        <div className="flex w-full items-center justify-between text-left">
          <span className="text-sm font-semibold text-[#F4F5F7]">{title}</span>
          {requiredTag ? (
            <span className="rounded-full border border-white/15 bg-white/[0.06] px-2 py-0.5 text-[10px] font-medium uppercase tracking-wider text-[#A0A6B4]">
              {requiredTag}
            </span>
          ) : null}
        </div>

        <span
          className={cn(
            "grid size-10 place-items-center rounded-xl border transition-[transform,colors] duration-150",
            reject || error
              ? "border-[#F87171]/40 bg-[#F87171]/10 text-[#F87171]"
              : file || over
                ? "border-[#5EEAD4]/50 bg-[#5EEAD4]/15 text-[#5EEAD4]"
                : "border-white/15 bg-white/[0.06] text-[#A0A6B4] group-hover/drop:-translate-y-0.5 group-hover/drop:text-[#F4F5F7]"
          )}
        >
          {reject || error ? (
            <XIcon className="size-4" />
          ) : file ? (
            <FileSpreadsheet className="size-4" />
          ) : (
            <ArrowUpIcon className="size-4" />
          )}
        </span>

        <div className="space-y-1">
          <p className="text-xs font-medium text-[#F4F5F7]">
            {reject
              ? "Drop a single .csv file"
              : over
                ? "Release to attach CSV"
                : file
                  ? file.name
                  : "Drop CSV or click to browse"}
          </p>
          <p id={`${id}-hint`} className="text-[11px] text-[#A0A6B4] tabular">
            {error ? (
              <span className="text-[#F87171]">{error}</span>
            ) : file ? (
              <span className="inline-flex items-center gap-1 text-[#5EEAD4]">
                <CheckIcon className="size-3" /> {formatBytes(file.size)} attached
              </span>
            ) : (
              subtitle
            )}
          </p>
        </div>
      </div>

      {file ? (
        <div className="mt-2 flex items-center justify-between rounded-xl border border-white/10 bg-white/[0.04] px-3 py-1.5 text-xs">
          <span className="truncate text-[#A0A6B4]">{file.name}</span>
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation();
              setError(null);
              onFileSelect(null);
            }}
            className="ml-2 rounded-md p-1 text-[#A0A6B4] transition-colors duration-150 hover:bg-white/10 hover:text-[#F4F5F7]"
            aria-label={`Remove ${file.name}`}
          >
            <XIcon className="size-3.5" />
          </button>
        </div>
      ) : null}

      <span className="sr-only" aria-live="polite">
        {announce}
      </span>
    </div>
  );
}
