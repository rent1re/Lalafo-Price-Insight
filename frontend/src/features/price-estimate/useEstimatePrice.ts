import { useState, useEffect } from "react";
import type { Draft, Estimate } from "../../entities";
import { api } from "../../api";
export function useEstimatePrice(data: Draft) {
  const [result, set] = useState<Estimate | string>("");
  useEffect(() => {
    if (!data.brand.trim() || !data.category) {
      set("Выберите категорию и укажите бренд");
      return;
    }
    set("Считаем…");
    const controller = new AbortController();
    const timer = setTimeout(
      () =>
        api
          .estimate(data, controller.signal)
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
  }, [data]);
  return result;
}
