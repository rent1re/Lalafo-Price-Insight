import { useState, useEffect } from "react";
import type { Draft, Estimate } from "../../entities";
import { api } from "../../api";
// price is the seller price; when set, the API also returns the market label for it.
export function useEstimatePrice(data: Draft, price?: number) {
  const [result, set] = useState<Estimate | string>("");
  useEffect(() => {
    if (!data.brand.trim() || !data.category) {
      set("Выберите категорию и укажите бренд");
      return;
    }
    // Keep the previous estimate on screen while the next one loads,
    // but drop its label: it belonged to the previous price.
    set((previous) =>
      typeof previous === "string"
        ? "Считаем…"
        : { ...previous, label: undefined },
    );
    const controller = new AbortController();
    const timer = setTimeout(
      () =>
        api
          .estimate(price ? { ...data, price } : data, controller.signal)
          .then(set)
          .catch((e) => {
            if (!controller.signal.aborted) set(e.message);
          }),
      500,
    );
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [data, price]);
  return result;
}
