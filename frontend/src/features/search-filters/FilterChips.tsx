import { conditions, labels } from "../../entities";
import { CloseIcon } from "../../shared/ui/icons";
import type { FilterValue } from "./Filters";

// The filters in force as chips: each one goes away with its cross, «Сбросить всё» clears them.
export function FilterChips({
  value,
  change,
  reset,
}: {
  value: FilterValue;
  change: (next: FilterValue) => void;
  reset: () => void; // clears the filters, keeps the sort order
}) {
  const chips: [string, FilterValue][] = [];
  if (value.q) chips.push([`«${value.q}»`, { ...value, q: "" }]);
  if (value.category) chips.push([value.category, { ...value, category: "" }]);
  if (value.label) chips.push([labels[value.label], { ...value, label: "" }]);
  if (value.condition)
    chips.push([conditions[value.condition], { ...value, condition: "" }]);
  const [lo, hi] = [value.price_min, value.price_max].map((v) =>
    v ? Number(v).toLocaleString("ru-RU") : "",
  );
  if (lo || hi)
    chips.push([
      lo && hi ? `${lo}–${hi} сом` : lo ? `от ${lo} сом` : `до ${hi} сом`,
      { ...value, price_min: "", price_max: "" },
    ]);
  if (!chips.length) return null;
  return (
    <div className="chips" aria-label="Выбранные фильтры">
      {chips.map(([text, next]) => (
        <button
          key={text}
          type="button"
          className="chip"
          onClick={() => change(next)}
          aria-label={`Убрать фильтр ${text}`}
        >
          {text}
          <CloseIcon size={14} />
        </button>
      ))}
      {chips.length > 1 && (
        <button type="button" className="link" onClick={reset}>
          Сбросить всё
        </button>
      )}
    </div>
  );
}
