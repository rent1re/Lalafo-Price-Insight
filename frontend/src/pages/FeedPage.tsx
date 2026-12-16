import { useEffect, useState } from "react";
import { Filters } from "../features/search-filters/Filters";
import { Card } from "../features/listing-feed/Card";
import { api } from "../api";
import type { Label, Listing } from "../entities";

export function FeedPage({ categories }: { categories: string[] }) {
  const [filter, set] = useState({ q: "", category: "", label: "" as Label | "", offset: 0 });
  const [items, show] = useState<Listing[]>();
  const [error, fail] = useState("");
  useEffect(() => {
    let live = true;
    show(undefined);
    fail("");
    api.listings(filter.q, filter.category, filter.label, filter.offset)
      .then((rows) => { if (live) show(rows); })
      .catch((e) => { if (live) fail(e.message); });
    return () => { live = false; };
  }, [filter]);
  return <>
    <Filters categories={categories} change={(q, category, label) => set({ q, category, label, offset: 0 })} />
    {error && <section className="empty-state" role="alert"><h2>Не удалось загрузить объявления</h2><p>{error}</p></section>}
    {!items && !error && <div className="feed-grid" aria-label="Загрузка объявлений">{Array.from({ length: 6 }, (_, i) => <div className="skeleton" key={i}><i /><i /><i /></div>)}</div>}
    {items?.length === 0 && <section className="empty-state"><span aria-hidden="true">⌕</span><h2>Объявлений пока нет</h2><p>Попробуйте изменить запрос или фильтры</p></section>}
    {items && items.length > 0 && <div className="feed-grid">{items.map((item) => <Card key={item.id} item={item} remove={async () => {
      if (!confirm("Удалить объявление?")) return;
      try { await api.remove(item.id); set({ ...filter }); } catch (e) { fail((e as Error).message); }
    }} />)}</div>}
    <nav className="pagination" aria-label="Страницы объявлений">
      {filter.offset > 0 && <button className="button button--secondary" onClick={() => set({ ...filter, offset: filter.offset - 30 })}>Назад</button>}
      {items?.length === 30 && <button className="button button--secondary" onClick={() => set({ ...filter, offset: filter.offset + 30 })}>Далее</button>}
    </nav>
  </>;
}
