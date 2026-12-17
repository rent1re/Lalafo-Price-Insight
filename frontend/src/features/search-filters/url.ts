import { conditions, labels } from "../../entities";
import { EMPTY, sorts, type FilterValue } from "./Filters";

// The feed's filters live in the address (/?category=Смартфоны&q=iphone&page=2): a filtered feed
// can be shared, survives a reload, and the browser's «back» returns the previous filter.
// Values the API would reject (an unknown label, letters in a price) are dropped.
const allowed: Partial<Record<keyof FilterValue, (v: string) => boolean>> = {
  label: (v) => v in labels,
  condition: (v) => v in conditions,
  sort: (v) => v in sorts,
  price_min: (v) => /^\d{1,12}$/.test(v),
  price_max: (v) => /^\d{1,12}$/.test(v),
};

export type FeedState = { value: FilterValue; page: number };

export function fromSearch(search: string): FeedState {
  const p = new URLSearchParams(search);
  const value = { ...EMPTY };
  for (const key of Object.keys(EMPTY) as (keyof FilterValue)[]) {
    const v = p.get(key) ?? "";
    if (v && (allowed[key]?.(v) ?? true)) Object.assign(value, { [key]: v });
  }
  const page = Number(p.get("page"));
  return { value, page: Number.isInteger(page) && page > 1 ? page : 1 };
}

export function feedPath(value: FilterValue, page = 1): string {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(value)) if (v) p.set(k, v);
  if (page > 1) p.set("page", String(page));
  return "/" + (p.size ? "?" + p : "");
}

// A link into the feed with one filter set. On the feed it adds to the filters in force
// («ниже рынка» inside «Смартфоны»); from any other page it starts a fresh feed.
export function feedHref(patch: Partial<FilterValue>): string {
  const base =
    location.pathname === "/" ? fromSearch(location.search).value : EMPTY;
  return feedPath({ ...base, ...patch });
}
