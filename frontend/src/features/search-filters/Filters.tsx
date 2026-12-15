export function Filters({
  categories,
  change,
}: {
  categories: string[];
  change: (q: string, c: string) => void;
}) {
  return (
    <form
      className="filters"
      onSubmit={(e) => {
        e.preventDefault();
        const f = new FormData(e.currentTarget);
        change(String(f.get("q")), String(f.get("category")));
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
      <button>Найти</button>
    </form>
  );
}
