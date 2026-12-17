// Favorites live only in this browser (localStorage): no account, no server, no migration.
import { useEffect, useState } from "react";

const KEY = "lalafo-price-insight.favorites";
const CHANGE = "app:favorites";

function read(): string[] {
  try {
    const ids = JSON.parse(localStorage.getItem(KEY) ?? "[]");
    return Array.isArray(ids) ? ids.filter((x) => typeof x === "string") : [];
  } catch {
    return [];
  }
}

export function toggleFavorite(id: string) {
  const ids = read();
  const next = ids.includes(id) ? ids.filter((x) => x !== id) : [id, ...ids];
  try {
    localStorage.setItem(KEY, JSON.stringify(next));
  } catch {
    return; // private mode or full storage: favorites just do not stick
  }
  window.dispatchEvent(new Event(CHANGE));
}

export function forgetFavorite(id: string) {
  if (read().includes(id)) toggleFavorite(id);
}

// The saved ids, newest first; every component using it updates together (and across tabs).
export function useFavorites(): string[] {
  const [ids, setIds] = useState(read);
  useEffect(() => {
    const update = () => setIds(read());
    window.addEventListener(CHANGE, update);
    window.addEventListener("storage", update);
    return () => {
      window.removeEventListener(CHANGE, update);
      window.removeEventListener("storage", update);
    };
  }, []);
  return ids;
}
