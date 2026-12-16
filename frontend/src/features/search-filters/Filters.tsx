import { labels, type Label } from "../../entities";
export function Filters({
  categories,
  change,
}: {
  categories: string[];
  change: (q: string, c: string, label: Label | "") => void;
}) {
  return (
    <form
      className="filters"
      onSubmit={(e) => {
        e.preventDefault();
        const f = new FormData(e.currentTarget);
        change(
          String(f.get("q")),
          String(f.get("category")),
          String(f.get("label")) as Label | "",
        );
      }}
    >
      <input
        name="q"
        placeholder="Название, бренд или описание"
        aria-label="Поиск"
      />
      <select name="category" aria-label="Категория">
        <option value="">Все категории</option>
        {categories.map((c) => (
          <option key={c}>{c}</option>
        ))}
      </select>
      <select name="label" aria-label="Цена">
        <option value="">Все цены</option>
        {Object.entries(labels).map(([k, v]) => (
          <option key={k} value={k}>
            {v}
          </option>
        ))}
      </select>
      <button>Найти</button>
    </form>
  );
}
