import { useEffect, useState } from "react";
import { Filters } from "../features/search-filters/Filters";
import { Card } from "../features/listing-feed/Card";
import { api } from "../api";
import type { Label, Listing } from "../entities";
export function FeedPage({
  categories,
  userId,
}: {
  categories: string[];
  userId?: string;
}) {
  const [filter, set] = useState({
    q: "",
    category: "",
    label: "" as Label | "",
    offset: 0,
  });
  const [items, show] = useState<Listing[]>();
  const [error, fail] = useState("");
  useEffect(() => {
    let live = true;
    show(undefined);
    fail("");
    api
      .listings(filter.q, filter.category, filter.label, filter.offset)
      .then((rows) => {
        if (live) show(rows);
      })
      .catch((e) => {
        if (live) fail(e.message);
      });
    return () => {
      live = false;
    };
  }, [filter]);
  return (
    <>
      <Filters
        categories={categories}
        change={(q, category, label) => set({ q, category, label, offset: 0 })}
      />
      {error && <p role="alert">{error}</p>}
      {!items && !error && "Загрузка…"}
      {items?.length === 0 &&
        (filter.q || filter.category || filter.label
          ? "Ничего не нашлось. Попробуйте изменить запрос или фильтры"
          : "Объявлений пока нет. Разместите первое и посмотрите оценку цены")}
      {items?.map((item) => (
        <Card
          key={item.id}
          item={item}
          remove={
            item.owner_id && item.owner_id === userId
              ? async () => {
                  if (!confirm("Удалить объявление?")) return;
                  try {
                    await api.remove(item.id);
                    set({ ...filter });
                  } catch (e) {
                    fail((e as Error).message);
                  }
                }
              : undefined
          }
        />
      ))}
      {filter.offset > 0 && (
        <button onClick={() => set({ ...filter, offset: filter.offset - 30 })}>
          Назад
        </button>
      )}
      {items?.length === 30 && (
        <button onClick={() => set({ ...filter, offset: filter.offset + 30 })}>
          Далее
        </button>
      )}
    </>
  );
}
