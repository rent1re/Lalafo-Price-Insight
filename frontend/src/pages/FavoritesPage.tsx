import { useEffect, useState } from "react";
import { api, HttpError } from "../api";
import type { ListingDetail } from "../entities";
import { Card } from "../features/listing-feed/Card";
import { forgetFavorite, useFavorites } from "../shared/favorites";
import { navigate } from "../shared/router";
import { HeartIcon } from "../shared/ui/icons";

// Listings saved in this browser. A listing deleted since then is dropped from the list.
export function FavoritesPage() {
  const ids = useFavorites();
  const [items, setItems] = useState<ListingDetail[]>();
  const key = ids.join(",");
  useEffect(() => {
    let live = true;
    Promise.all(
      key
        .split(",")
        .filter(Boolean)
        .map((id) =>
          api.listing(id).catch((e) => {
            if (e instanceof HttpError && e.status === 404) forgetFavorite(id);
            return null;
          }),
        ),
    ).then((found) => {
      if (live) setItems(found.filter((x): x is ListingDetail => x !== null));
    });
    return () => {
      live = false;
    };
  }, [key]);
  if (!items)
    return (
      <p className="loading-note" role="status">
        Загружаем избранное…
      </p>
    );
  if (!items.length)
    return (
      <section className="state">
        <span className="state__icon">
          <HeartIcon size={32} />
        </span>
        <h2>В избранном пока пусто</h2>
        <p>
          Нажмите на сердечко у объявления, чтобы вернуться к нему позже.
          Избранное хранится только в этом браузере.
        </p>
        <button type="button" onClick={() => navigate("/")}>
          К ленте
        </button>
      </section>
    );
  return (
    <div className="feed-grid">
      {items.map((item) => (
        <Card key={item.id} item={item} />
      ))}
    </div>
  );
}
