import { useCallback, useEffect, useState } from "react";
import {
  EMPTY,
  Filters,
  sorts,
  type FilterValue,
} from "../features/search-filters/Filters";
import { CategoryBar } from "../features/search-filters/CategoryBar";
import { FilterChips } from "../features/search-filters/FilterChips";
import { conditions, labels } from "../entities";
import { Card } from "../features/listing-feed/Card";
import { api } from "../api";
import type { Listing } from "../entities";
import { AlertIcon, SearchIcon } from "../shared/ui/icons";
import { deleteListing, useConfirm } from "../shared/ui/useConfirm";

const PAGE = 30;

// The filters live in the address (/?category=Смартфоны&q=iphone), so a filtered feed can be
// shared, survives a reload and comes back after «К ленте».
// Values the API would reject (an unknown label, letters in a price) are dropped.
const allowed: Partial<Record<keyof FilterValue, (v: string) => boolean>> = {
  label: (v) => v in labels,
  condition: (v) => v in conditions,
  sort: (v) => v in sorts,
  price_min: (v) => /^\d{1,12}$/.test(v),
  price_max: (v) => /^\d{1,12}$/.test(v),
};

function fromUrl(): FilterValue {
  const p = new URLSearchParams(location.search);
  const value = { ...EMPTY };
  for (const key of Object.keys(EMPTY) as (keyof FilterValue)[]) {
    const v = p.get(key) ?? "";
    if (v && (allowed[key]?.(v) ?? true)) Object.assign(value, { [key]: v });
  }
  return value;
}

function only(filter: FilterValue & { offset: number }): FilterValue {
  const { offset: _, ...value } = filter;
  return value;
}

function toUrl(value: FilterValue) {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(value)) if (v) p.set(k, v);
  const path = "/" + (p.size ? "?" + p : "");
  if (path !== location.pathname + location.search)
    history.replaceState(null, "", path);
}

export function plural(n: number, one: string, few: string, many: string) {
  const d = n % 10;
  const dd = n % 100;
  if (d === 1 && dd !== 11) return `${n} ${one}`;
  if (d >= 2 && d <= 4 && (dd < 12 || dd > 14)) return `${n} ${few}`;
  return `${n} ${many}`;
}

export function FeedPage({
  categories,
  userId,
  create,
}: {
  categories: string[];
  userId?: string;
  create: () => void;
}) {
  const [filter, set] = useState<FilterValue & { offset: number }>(() => ({
    ...fromUrl(),
    offset: 0,
  }));
  const [items, show] = useState<Listing[]>();
  const [error, fail] = useState("");
  const [confirm, dialog] = useConfirm();
  useEffect(() => {
    let live = true;
    show(undefined);
    fail("");
    api
      .listings(only(filter), filter.offset)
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
  const change = useCallback(
    (next: FilterValue) => set({ ...next, offset: 0 }),
    [],
  );
  const value = only(filter);
  useEffect(() => toUrl(only(filter)), [filter]);
  // Sorting only orders the feed; it does not hide anything.
  const filtered = Object.entries(value).some(([k, v]) => k !== "sort" && v);
  const count =
    items?.length && filter.offset === 0 && items.length < PAGE
      ? plural(items.length, "объявление", "объявления", "объявлений")
      : items?.length
        ? `Страница ${filter.offset / PAGE + 1}`
        : "—";
  return (
    <>
      {dialog}
      <CategoryBar
        categories={categories}
        value={filter.category}
        change={(category) => change({ ...value, category })}
      />
      <Filters value={value} change={change} />
      <FilterChips
        value={value}
        change={change}
        reset={() => change({ ...EMPTY, sort: filter.sort })}
      />
      <div className="section-head">
        <h2>{filter.category || "Все объявления"}</h2>
        <span>{count}</span>
      </div>
      {error ? (
        <section className="state" role="alert">
          <span className="state__icon state__icon--error">
            <AlertIcon size={32} />
          </span>
          <h2>Не удалось загрузить объявления</h2>
          <p>{error}</p>
          <button type="button" onClick={() => set({ ...filter })}>
            Повторить
          </button>
        </section>
      ) : !items ? (
        <>
          <div className="feed-grid" aria-hidden="true">
            {Array.from({ length: 4 }, (_, i) => (
              <div className="skeleton" key={i}>
                <i />
                <i />
                <i />
                <i />
                <i />
              </div>
            ))}
          </div>
          <p className="loading-note" role="status">
            Загружаем объявления…
          </p>
        </>
      ) : items.length === 0 ? (
        <section className="state">
          <span className="state__icon">
            <SearchIcon size={32} />
          </span>
          {filtered ? (
            <>
              <h2>
                {filter.category && !filter.q && !filter.label
                  ? `В категории «${filter.category}» пока нет объявлений`
                  : "Ничего не найдено"}
              </h2>
              <p>
                Измените запрос или сбросьте фильтры. Рыночную цену можно узнать
                и без объявлений: начните размещать товар — оценка появится в
                форме.
              </p>
              <button
                type="button"
                className="button--secondary"
                onClick={() => set({ ...EMPTY, sort: filter.sort, offset: 0 })}
              >
                Сбросить фильтры
              </button>
            </>
          ) : (
            <>
              <h2>Объявлений пока нет</h2>
              <p>Разместите первое и посмотрите рыночную оценку цены.</p>
              <button type="button" onClick={create}>
                + Разместить объявление
              </button>
            </>
          )}
        </section>
      ) : (
        <div className="feed-grid">
          {items.map((item) => (
            <Card
              key={item.id}
              item={item}
              remove={
                item.owner_id && item.owner_id === userId
                  ? async () => {
                      if (!(await confirm(deleteListing(item.title)))) return;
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
        </div>
      )}
      {(filter.offset > 0 || items?.length === PAGE) && (
        <nav className="pagination" aria-label="Страницы объявлений">
          {filter.offset > 0 && (
            <button
              type="button"
              className="button--secondary"
              onClick={() => set({ ...filter, offset: filter.offset - PAGE })}
            >
              Назад
            </button>
          )}
          {items?.length === PAGE && (
            <button
              type="button"
              className="button--secondary"
              onClick={() => set({ ...filter, offset: filter.offset + PAGE })}
            >
              Далее
            </button>
          )}
        </nav>
      )}
    </>
  );
}
