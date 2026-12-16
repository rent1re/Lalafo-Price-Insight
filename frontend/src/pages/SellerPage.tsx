import { useEffect, useState } from "react";
import { api, HttpError } from "../api";
import type { Listing, SellerProfile } from "../entities";
import { Card } from "../features/listing-feed/Card";
import { navigate } from "../shared/router";
import { onSiteSince } from "../shared/since";
import { AlertIcon, SearchIcon } from "../shared/ui/icons";
import { Avatar } from "../shared/ui/Avatar";
import { plural } from "./FeedPage";
import { deleteListing, useConfirm } from "../shared/ui/useConfirm";

const PAGE = 30;

type State =
  | { status: "loading" }
  | { status: "missing" }
  | { status: "error"; message: string }
  | { status: "ready"; seller: SellerProfile; items: Listing[] };

export function SellerPage({ id, userId }: { id: string; userId?: string }) {
  const [state, setState] = useState<State>({ status: "loading" });
  const [offset, setOffset] = useState(0);
  const [attempt, retry] = useState(0);
  const [confirm, dialog] = useConfirm();
  const mine = userId === id;
  useEffect(() => setOffset(0), [id]);
  useEffect(() => {
    let live = true;
    setState({ status: "loading" });
    Promise.all([api.seller(id), api.sellerListings(id, offset)])
      .then(([seller, items]) => {
        if (live) setState({ status: "ready", seller, items });
      })
      .catch((e) => {
        if (!live) return;
        if (e instanceof HttpError && (e.status === 404 || e.status === 422))
          setState({ status: "missing" });
        else setState({ status: "error", message: (e as Error).message });
      });
    return () => {
      live = false;
    };
  }, [id, offset, attempt]);
  useEffect(() => {
    if (state.status === "ready")
      document.title = `${state.seller.display_name} · Price Insight`;
    return () => {
      document.title = "Lalafo · Оценка цены";
    };
  }, [state]);

  if (state.status === "loading")
    return (
      <>
        <div className="seller-head" aria-hidden="true">
          <div className="skeleton seller-head__skeleton">
            <i />
            <i />
            <i />
          </div>
        </div>
        <p className="loading-note" role="status">
          Загружаем профиль продавца…
        </p>
      </>
    );
  if (state.status === "missing")
    return (
      <section className="state">
        <span className="state__icon">
          <SearchIcon size={32} />
        </span>
        <h2>Продавец не найден</h2>
        <p>Возможно, аккаунт удалён или в ссылке ошибка.</p>
        <button type="button" onClick={() => navigate("/")}>
          К ленте
        </button>
      </section>
    );
  if (state.status === "error")
    return (
      <section className="state" role="alert">
        <span className="state__icon state__icon--error">
          <AlertIcon size={32} />
        </span>
        <h2>Не удалось загрузить профиль</h2>
        <p>{state.message}</p>
        <button type="button" onClick={() => retry((n) => n + 1)}>
          Повторить
        </button>
      </section>
    );

  const { seller, items } = state;
  const remove = async (item: Listing) => {
    if (!(await confirm(deleteListing(item.title)))) return;
    try {
      await api.remove(item.id);
      retry((n) => n + 1);
    } catch (e) {
      setState({ status: "error", message: (e as Error).message });
    }
  };
  return (
    <>
      {dialog}
      <section className="seller-head">
        <span className="seller-head__avatar" aria-hidden="true">
          <Avatar url={seller.avatar_url} size={36} />
        </span>
        <div className="seller-head__info">
          <h1>{seller.display_name}</h1>
          <p className="seller-head__meta">
            {[seller.city, onSiteSince(seller.created_at)]
              .filter(Boolean)
              .join(" · ")}
          </p>
          {seller.about && <p className="seller-head__about">{seller.about}</p>}
        </div>
        {mine && (
          <button
            type="button"
            className="button--secondary seller-head__edit"
            onClick={() => navigate("/profile/edit")}
          >
            Редактировать профиль
          </button>
        )}
      </section>

      <div className="section-head">
        <h2>Объявления продавца</h2>
        <span>
          {plural(
            seller.listings_count,
            "объявление",
            "объявления",
            "объявлений",
          )}
        </span>
      </div>
      {items.length === 0 && offset === 0 ? (
        <section className="state">
          <span className="state__icon">
            <SearchIcon size={32} />
          </span>
          <h2>У продавца пока нет объявлений</h2>
          {mine ? (
            <>
              <p>Разместите первое и посмотрите рыночную оценку цены.</p>
              <button type="button" onClick={() => navigate("/new")}>
                + Разместить объявление
              </button>
            </>
          ) : (
            <p>Загляните позже.</p>
          )}
        </section>
      ) : (
        <div className="feed-grid">
          {items.map((item) => (
            <Card
              key={item.id}
              item={item}
              showSeller={false}
              remove={mine ? () => remove(item) : undefined}
            />
          ))}
        </div>
      )}
      {(offset > 0 || items.length === PAGE) && (
        <nav className="pagination" aria-label="Страницы объявлений продавца">
          {offset > 0 && (
            <button
              type="button"
              className="button--secondary"
              onClick={() => setOffset(offset - PAGE)}
            >
              Назад
            </button>
          )}
          {items.length === PAGE && (
            <button
              type="button"
              className="button--secondary"
              onClick={() => setOffset(offset + PAGE)}
            >
              Далее
            </button>
          )}
        </nav>
      )}
    </>
  );
}
