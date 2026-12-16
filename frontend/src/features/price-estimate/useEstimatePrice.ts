import { useState, useEffect } from "react";
import type { Draft, Estimate } from "../../entities";
import { api, HttpError } from "../../api";

export type EstimateState =
  | { status: "idle" } // category or brand missing
  | { status: "loading"; previous?: Estimate } // keep the last numbers on screen while counting
  | { status: "ready"; estimate: Estimate }
  | { status: "unavailable" } // 503: no market data for this item
  | { status: "error"; message: string; retry: () => void };

// price is the seller price; when set, the API also returns the market label for it.
export function useEstimatePrice(data: Draft, price?: number): EstimateState {
  const [state, set] = useState<EstimateState>({ status: "idle" });
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    if (!data.brand.trim() || !data.category) {
      set({ status: "idle" });
      return;
    }
    // Drop the previous label: it belonged to the previous price.
    set((s) => ({
      status: "loading",
      previous:
        s.status === "ready"
          ? { ...s.estimate, label: undefined }
          : s.status === "loading"
            ? s.previous
            : undefined,
    }));
    const controller = new AbortController();
    const timer = setTimeout(
      () =>
        api
          .estimate(price ? { ...data, price } : data, controller.signal)
          .then((estimate) => set({ status: "ready", estimate }))
          .catch((e) => {
            if (controller.signal.aborted) return;
            if (e instanceof HttpError && e.status === 503)
              set({ status: "unavailable" });
            else
              set({
                status: "error",
                message: (e as Error).message,
                retry: () => setAttempt((n) => n + 1),
              });
          }),
      500,
    );
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [data, price, attempt]);
  return state;
}
