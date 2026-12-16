import { useEffect, useState } from "react";
import { labels, type Label } from "../../entities";
import { ChevronIcon, SearchIcon } from "../../shared/ui/icons";

export type FilterValue = { q: string; category: string; label: Label | "" };

// Search applies itself after a short pause in typing (or on Enter); the selects apply at once.
export function Filters({
  categories,
  value,
  change,
}: {
  categories: string[];
  value: FilterValue;
  change: (next: FilterValue) => void;
}) {
  const [q, setQ] = useState(value.q);
  useEffect(() => setQ(value.q), [value.q]);
  useEffect(() => {
    if (q === value.q) return;
    const timer = setTimeout(() => change({ ...value, q }), 350);
    return () => clearTimeout(timer);
  }, [q, value, change]);
  return (
    <form
      className="filters"
      role="search"
      onSubmit={(e) => {
        e.preventDefault();
        change({ ...value, q });
      }}
    >
      <label className="filters__search">
        <SearchIcon size={20} />
        <input
          type="search"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="Поиск по названию товара"
          aria-label="Поиск по названию товара"
        />
      </label>
      <label className="select">
        <select
          value={value.category}
          aria-label="Категория"
          onChange={(e) => change({ ...value, category: e.target.value })}
        >
          <option value="">Категория: все</option>
          {categories.map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </select>
        <ChevronIcon size={18} />
      </label>
      <label className="select">
        <select
          value={value.label}
          aria-label="Оценка цены"
          onChange={(e) =>
            change({ ...value, label: e.target.value as Label | "" })
          }
        >
          <option value="">Оценка цены: все</option>
          {Object.entries(labels).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </select>
        <ChevronIcon size={18} />
      </label>
    </form>
  );
}
