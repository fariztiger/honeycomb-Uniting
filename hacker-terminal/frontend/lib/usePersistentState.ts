"use client";

import { useEffect, useState } from "react";

/**
 * State that survives reloads. Loads after mount, so server and client markup match.
 * Use "session" for secrets (cleared when the tab closes).
 */
export function usePersistentState<T>(key: string, initial: T, storage: "local" | "session" = "local") {
  const [value, setValue] = useState<T>(initial);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    const store = storage === "local" ? window.localStorage : window.sessionStorage;
    const raw = store.getItem(key);
    if (raw !== null) {
      try {
        setValue(JSON.parse(raw) as T);
      } catch {
        /* ignore corrupt entries */
      }
    }
    setReady(true);
  }, [key, storage]);

  useEffect(() => {
    if (!ready) return;
    const store = storage === "local" ? window.localStorage : window.sessionStorage;
    store.setItem(key, JSON.stringify(value));
  }, [key, storage, value, ready]);

  return [value, setValue, ready] as const;
}
