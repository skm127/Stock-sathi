import React from "react";
import { api } from "@/api/client";

/**
 * Subscribe a page/widget to automatic real-time updates when:
 * 1) any mutation happens anywhere in the UI (`stocksaathi:updated`),
 * 2) the tab regains focus, or
 * 3) backend `auto_sync_at` advances on a lightweight 15s pulse.
 */
export function useAutoSync(onSync: () => void, intervalMs = 15000): void {
  const saved = React.useRef(onSync);
  const lastSyncRef = React.useRef<string | null>(null);

  React.useEffect(() => {
    saved.current = onSync;
  }, [onSync]);

  React.useEffect(() => {
    const handleEvent = () => saved.current();
    const handleFocus = () => saved.current();

    window.addEventListener("stocksaathi:updated", handleEvent);
    window.addEventListener("focus", handleFocus);

    const timer = window.setInterval(async () => {
      try {
        const pulse = await api.getSyncStatus();
        if (pulse.auto_sync_at && lastSyncRef.current && pulse.auto_sync_at !== lastSyncRef.current) {
          saved.current();
        }
        if (pulse.auto_sync_at) {
          lastSyncRef.current = pulse.auto_sync_at;
        }
      } catch {
        // Ignore transient offline polls
      }
    }, intervalMs);

    return () => {
      window.removeEventListener("stocksaathi:updated", handleEvent);
      window.removeEventListener("focus", handleFocus);
      window.clearInterval(timer);
    };
  }, [intervalMs]);
}
