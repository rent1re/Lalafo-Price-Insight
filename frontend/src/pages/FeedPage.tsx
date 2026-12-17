import { useCallback, useEffect, useMemo, useState } from "react";
import {
  EMPTY,
  Filters,
  type FilterValue,
} from "../features/search-filters/Filters";
import { CategoryBar } from "../features/search-filters/CategoryBar";
import { FilterChips } from "../features/search-filters/FilterChips";
import { feedPath, fromSearch } from "../features/search-filters/url";
import { Card } from "../features/listing-feed/Card";
import { PhotoResults } from "../features/photo-search/PhotoResults";
import { api } from "../api";
import type { Listing } from "../entities";
import { AlertIcon, SearchIcon } from "../shared/ui/icons";
import { deleteListing, useConfirm } from "../shared/ui/useConfirm";
import { navigate, useSearch } from "../shared/router";

const PAGE = 30;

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
  photoSearch = false,
}: {
  categories: string[];
  userId?: string;
  create: () => void;
  photoSearch?: boolean;
}) {
  // Photo search replaces the feed until closed; a photo cannot live in the address.
  const [photo, setPhoto] = useState<File | null>(null);
  const pickAnother = () =>
    document.querySelector<HTMLButtonElement>(".filters__photo")?.click();
  // The address is the only source of the filters: the logo, a breadcrumb, «back» and a shared
  // link all just change it, and the feed follows.
  const search = useSearch();
  const { value, page } = useMemo(() => fromSearch(search), [search]);
  const filter = { ...value, offset: (page - 1) * PAGE };
  const [reload, refresh] = useState(0);
  const [items, show] = useState<Listing[]>();
  const [error, fail] = useState("");
  const [confirm, dialog] = useConfirm();
  useEffect(() => {
    let live = true;
    show(undefined);
    fail("");
    api
      .listings(value, (page - 1) * PAGE)
      .then((rows) => {
        if (live) show(rows);
      })
      .catch((e) => {
        if (live) fail(e.message);
      });
    return () => {
      live = false;
    };
  }, [value, page, reload]);
  // typing=true is a pause while typing in search or price. The first pause adds a history
  // entry, the next ones replace it, so «back» skips the half-typed words.
  const typed = Boolean(value.q || value.price_min || value.price_max);
  const change = useCallback(
    (next: FilterValue, typing = false) => {
      setPhoto(null); // a filter means the user is back to the feed
      navigate(feedPath(next), typing && typed, false);
    },
    [typed],
  );
  const goTo = (n: number) => navigate(feedPath(value, n));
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
      <Filters
        value={value}
        change={change}
        byPhoto={photoSearch ? setPhoto : undefined}
      />
      {photo ? (
        <PhotoResults
          file={photo}
          another={pickAnother}
          close={() => setPhoto(null)}
        />
      ) : (
        <>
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
              <button type="button" onClick={() => refresh((n) => n + 1)}>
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
                    Измените запрос или сбросьте фильтры. Рыночную цену можно
                    узнать и без объявлений: начните размещать товар — оценка
                    появится в форме.
                  </p>
                  <button
                    type="button"
                    className="button--secondary"
                    onClick={() => change({ ...EMPTY, sort: filter.sort })}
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
                          if (!(await confirm(deleteListing(item.title))))
                            return;
                          try {
                            await api.remove(item.id);
                            refresh((n) => n + 1);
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
                  onClick={() => goTo(page - 1)}
                >
                  Назад
                </button>
              )}
              {items?.length === PAGE && (
                <button
                  type="button"
                  className="button--secondary"
                  onClick={() => goTo(page + 1)}
                >
                  Далее
                </button>
              )}
            </nav>
          )}
        </>
      )}
    </>
  );
}
