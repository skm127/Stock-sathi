import React from "react";
import { AlertTriangle, CheckCircle2, Mic, MicOff, PackagePlus, Sparkles } from "lucide-react";
import { api } from "@/api/client";
import { GlassCard } from "@/components/ui/GlassCard";
import type { AppLang } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import type { ActionItem } from "@/types";

const ALIASES: Record<string, string[]> = {
  basmati: ["rice", "chawal", "चावल", "ଚାଉଳ"],
  atta: ["wheat", "aashirvaad", "aata", "आटा", "ଅଟା"],
  sugar: ["madhur", "chini", "चीनी", "ଚିନି"],
  mustard: ["sarson", "सरसों", "ସୋରିଷ", "oil", "tel", "तेल", "ତେଲ"],
  sunflower: ["fortune oil", "tel", "तेल", "ତେଲ"],
  ghee: ["amul ghee", "घी", "ଘିଅ"],
  besan: ["gram flour", "बेसन", "ବେସନ"],
  toor: ["dal", "arhar", "दाल", "ଡାଲି"],
  tea: ["chai", "चाय", "ଚା"],
  milk: ["taaza", "doodh", "दूध", "କ୍ଷୀର"],
  salt: ["namak", "नमक", "ଲୁଣ"],
};

const QUICK_SAMPLES: Record<AppLang, string[]> = {
  en: ["Basmati Rice 2 box received", "Sugar 3 box arrived", "Tata Tea shortage"],
  hi: ["चावल 2 पेटी आया", "चीनी 3 पेटी मिला", "चाय कम है"],
  or: ["ଚାଉଳ 2 ପେଟି ଆସିଲା", "ଚିନି 3 ପେଟି ଆସିଲା", "ଚା କମ ଅଛି"],
};

interface ParsedVoiceIntent {
  item: ActionItem | null;
  mode: "received" | "shortage";
  quantityUnits: number;
  boxes: number;
  rawText: string;
}

function parseVoiceCommand(text: string, items: ActionItem[]): ParsedVoiceIntent {
  const lower = text.toLowerCase();
  const isShortage =
    /\b(short|shortage|empty|khatam|kam|nil)\b/i.test(lower) ||
    /कम|ख़त्म|खत्म|କମ|ସରି/i.test(text);

  const numMatch = text.match(/(\d+(?:\.\d+)?)/);
  const rawQty = numMatch ? Math.max(1, Math.round(Number(numMatch[1]))) : 1;
  const isBox =
    /\b(box|boxes|pack|packs|carton|peti|case)\b/i.test(lower) ||
    /पेटी|पैक|ବକ୍ସ|ପେଟି/i.test(text);

  let bestItem: ActionItem | null = null;
  let bestScore = 0;

  for (const it of items) {
    const pname = it.product_name.toLowerCase();
    let score = 0;
    for (const token of pname.split(/\s+/)) {
      if (token.length >= 3 && lower.includes(token)) {
        score += 3;
      }
    }
    for (const [key, list] of Object.entries(ALIASES)) {
      if (pname.includes(key) && (lower.includes(key) || list.some((a) => lower.includes(a) || text.includes(a)))) {
        score += 5;
      }
    }
    if (lower.includes(it.product_id.toLowerCase())) {
      score += 8;
    }
    if (score > bestScore) {
      bestScore = score;
      bestItem = it;
    }
  }

  const pack = bestItem && bestItem.pack_size > 0 ? bestItem.pack_size : 1;
  return {
    item: bestItem,
    mode: isShortage ? "shortage" : "received",
    quantityUnits: isBox ? rawQty * pack : rawQty,
    boxes: isBox ? rawQty : Math.max(1, Math.round(rawQty / pack)),
    rawText: text,
  };
}

export function VoiceStockEntry({
  items,
  lang = "en",
  onApplied,
  onClose,
}: {
  items: ActionItem[];
  lang?: AppLang;
  onApplied?: (msg: string) => void;
  onClose?: () => void;
}) {
  const [text, setText] = React.useState("");
  const [listening, setListening] = React.useState(false);
  const [saving, setSaving] = React.useState(false);
  const [statusMsg, setStatusMsg] = React.useState<string | null>(null);
  const recRef = React.useRef<any>(null);

  const speechSupported =
    typeof window !== "undefined" &&
    Boolean((window as any).SpeechRecognition || (window as any).webkitSpeechRecognition);

  const parsed = React.useMemo(
    () => (text.trim() ? parseVoiceCommand(text, items) : null),
    [text, items]
  );

  const startMic = () => {
    if (!speechSupported) return;
    const SpeechRec = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    const rec = new SpeechRec();
    rec.lang = lang === "hi" ? "hi-IN" : lang === "or" ? "or-IN" : "en-IN";
    rec.interimResults = false;
    rec.maxAlternatives = 1;
    rec.onresult = (e: any) => {
      const heard = e?.results?.[0]?.[0]?.transcript ?? "";
      if (heard) setText(heard);
      setListening(false);
    };
    rec.onerror = () => setListening(false);
    rec.onend = () => setListening(false);
    recRef.current = rec;
    setListening(true);
    rec.start();
  };

  const stopMic = () => {
    recRef.current?.stop?.();
    setListening(false);
  };

  const handleConfirm = async () => {
    if (!parsed?.item) return;
    setSaving(true);
    try {
      if (parsed.mode === "shortage") {
        await api.reportShortage(
          parsed.item.product_id,
          `Voice shortage alert (${lang}): "${parsed.rawText}"`
        );
        const msg = `Shortage alert sent for ${parsed.item.product_name}.`;
        setStatusMsg(msg);
        onApplied?.(msg);
      } else {
        const res = await api.patchStock(parsed.item.product_id, {
          add_received_qty: parsed.quantityUnits,
        });
        const msg = `Added +${parsed.quantityUnits} pcs (${parsed.boxes} boxes) to ${parsed.item.product_name} -> Stock: ${res.current_stock}.`;
        setStatusMsg(msg);
        onApplied?.(msg);
      }
      setText("");
    } finally {
      setSaving(false);
    }
  };

  return (
    <GlassCard className="space-y-3 border-[#5EEAD4]/35 bg-[#5EEAD4]/[0.04] p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Mic className="h-4 w-4 text-[#5EEAD4]" />
          <div>
            <h2 className="text-sm font-semibold text-[#F4F5F7]">
              Speak &amp; Enter Stock ({lang === "hi" ? "हिन्दी" : lang === "or" ? "ଓଡ଼ିଆ" : "English"})
            </h2>
            <p className="text-xs text-[#A0A6B4]">
              Say or tap a phrase in English, Hindi, or Odia — auto-matches SKU, boxes &amp; updates inventory everywhere.
            </p>
          </div>
        </div>
        {onClose ? (
          <button
            type="button"
            onClick={onClose}
            className="text-xs text-[#A0A6B4] hover:text-[#F4F5F7]"
          >
            Close
          </button>
        ) : null}
      </div>

      <div className="flex flex-col gap-2 sm:flex-row">
        <input
          type="text"
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder='e.g. "Rice 2 box received" / "चावल 2 पेटी आया" / "ଚାଉଳ 2 ପେଟି ଆସିଲା"'
          className="flex-1 rounded-xl border border-white/15 bg-[#0B0D12] px-3.5 py-2.5 text-xs text-[#F4F5F7] placeholder:text-[#A0A6B4]/60 focus:border-[#5EEAD4] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5EEAD4]"
        />
        {speechSupported ? (
          <button
            type="button"
            onClick={listening ? stopMic : startMic}
            className={cn(
              "inline-flex items-center justify-center gap-1.5 rounded-xl px-4 py-2.5 text-xs font-semibold transition-colors duration-150",
              listening
                ? "bg-[#F87171] text-[#0B0D12]"
                : "bg-[#5EEAD4] text-[#0B0D12]"
            )}
          >
            {listening ? <MicOff className="h-3.5 w-3.5" /> : <Mic className="h-3.5 w-3.5" />}
            {listening ? "Listening..." : "Speak Now"}
          </button>
        ) : null}
      </div>

      <div className="flex flex-wrap items-center gap-1.5">
        <span className="text-[11px] text-[#A0A6B4]">Try:</span>
        {(QUICK_SAMPLES[lang] ?? QUICK_SAMPLES.en).map((phrase) => (
          <button
            key={phrase}
            type="button"
            onClick={() => setText(phrase)}
            className="rounded-lg border border-white/10 bg-white/[0.05] px-2.5 py-1 text-[11px] text-[#F4F5F7] transition-colors duration-150 hover:border-[#5EEAD4]/40"
          >
            &ldquo;{phrase}&rdquo;
          </button>
        ))}
      </div>

      {parsed ? (
        <div className="flex flex-col justify-between gap-3 rounded-xl border border-white/15 bg-[#121621] p-3 text-xs sm:flex-row sm:items-center">
          {parsed.item ? (
            <>
              <div className="flex items-center gap-2.5">
                {parsed.mode === "shortage" ? (
                  <AlertTriangle className="h-4 w-4 text-[#F87171]" />
                ) : (
                  <PackagePlus className="h-4 w-4 text-[#34D399]" />
                )}
                <div>
                  <span className="font-semibold text-[#F4F5F7]">{parsed.item.product_name}</span>
                  <span className="ml-2 text-[#A0A6B4]">
                    {parsed.mode === "shortage"
                      ? "Flag shelf shortage alert to Owner"
                      : `Add +${parsed.quantityUnits} units (${parsed.boxes} boxes)`}
                  </span>
                </div>
              </div>
              <button
                type="button"
                disabled={saving}
                onClick={handleConfirm}
                className="inline-flex items-center gap-1.5 rounded-xl bg-[#34D399] px-4 py-2 text-xs font-semibold text-[#0B0D12]"
              >
                <Sparkles className="h-3.5 w-3.5" />
                {saving ? "Updating..." : "Confirm & Auto-Sync"}
              </button>
            </>
          ) : (
            <span className="text-[#FBBF24]">
              Could not match SKU name yet — include words like Rice, Atta, Sugar, Oil, Dal, Tea, or product code.
            </span>
          )}
        </div>
      ) : null}

      {statusMsg ? (
        <p className="flex items-center gap-1.5 text-xs text-[#34D399]">
          <CheckCircle2 className="h-3.5 w-3.5" />
          {statusMsg}
        </p>
      ) : null}
    </GlassCard>
  );
}
