import React from "react";
import { Volume2, VolumeX } from "lucide-react";
import { UI_LABELS, type AppLang } from "@/lib/i18n";
import { cn } from "@/lib/utils";

const VOICE_LANG_MAP: Record<AppLang, string> = {
  en: "en-IN",
  hi: "hi-IN",
  or: "or-IN",
};

export function SpeakButton({
  text,
  lang = "en",
  label,
  className,
}: {
  text: string;
  lang?: AppLang;
  label?: string;
  className?: string;
}) {
  const [speaking, setSpeaking] = React.useState(false);
  const supported = typeof window !== "undefined" && "speechSynthesis" in window;

  React.useEffect(() => {
    return () => {
      if (supported && speaking) {
        window.speechSynthesis.cancel();
      }
    };
  }, [supported, speaking]);

  if (!supported || !text.trim()) return null;

  const toggleSpeak = (e: React.MouseEvent) => {
    e.stopPropagation();
    if (speaking) {
      window.speechSynthesis.cancel();
      setSpeaking(false);
      return;
    }

    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(text);
    const targetBcp = VOICE_LANG_MAP[lang] ?? "en-IN";
    utterance.lang = targetBcp;
    utterance.rate = 0.94;

    const voices = window.speechSynthesis.getVoices();
    const match =
      voices.find((v) => v.lang.toLowerCase().startsWith(targetBcp.toLowerCase())) ??
      voices.find((v) => v.lang.toLowerCase().startsWith(lang));
    if (match) {
      utterance.voice = match;
    }

    utterance.onend = () => setSpeaking(false);
    utterance.onerror = () => setSpeaking(false);
    setSpeaking(true);
    window.speechSynthesis.speak(utterance);
  };

  const t = UI_LABELS[lang];

  return (
    <button
      type="button"
      onClick={toggleSpeak}
      aria-label={speaking ? t.stopAudio : label ?? t.listen}
      className={cn(
        "inline-flex items-center gap-1.5 rounded-xl border px-2.5 py-1.5 text-xs font-medium transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5EEAD4]",
        speaking
          ? "border-[#5EEAD4]/60 bg-[#5EEAD4]/20 text-[#5EEAD4]"
          : "border-white/15 bg-white/[0.06] text-[#F4F5F7] hover:bg-white/[0.12]",
        className
      )}
    >
      {speaking ? (
        <>
          <VolumeX className="h-3.5 w-3.5 shrink-0" />
          <span>{t.stopAudio}</span>
        </>
      ) : (
        <>
          <Volume2 className="h-3.5 w-3.5 shrink-0 text-[#5EEAD4]" />
          <span>{label ?? t.listen}</span>
        </>
      )}
    </button>
  );
}
