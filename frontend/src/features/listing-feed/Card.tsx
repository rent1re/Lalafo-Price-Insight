import { FavoriteButton } from "../favorites/FavoriteButton";
import { photoSrc } from "../../api";
import { labels, conditions, type Listing } from "../../entities";
import { money } from "../../shared/ui/Price";
import { ListingMedia } from "../../shared/ui/ListingMedia";
import { linkTo } from "../../shared/router";
import { feedHref } from "../search-filters/url";
import { Avatar } from "../../shared/ui/Avatar";

export function Card({
  item,
  remove,
  showSeller = true,
}: {
  item: Listing;
  remove?: () => void;
  showSeller?: boolean;
}) {
  return (
    <article className="listing-card">
      <FavoriteButton id={item.id} className="favorite--card" />
      <ListingMedia
        category={item.category}
        photo={item.photo_url ? photoSrc(item.photo_url) : ""}
        alt={item.title}
      />
      <div className="listing-card__body">
        {item.label ? (
          <a
            className={`badge badge--link ${item.label}`}
            title={`Показать все: ${labels[item.label].toLowerCase()}`}
            {...linkTo(feedHref({ label: item.label }))}
          >
            {labels[item.label]}
          </a>
        ) : (
          <span className="badge none">Нет данных</span>
        )}
        <strong className="listing-card__price">{money(item.price)}</strong>
        <h2 className="listing-card__title">
          {/* The link stretches over the whole card (CSS ::after): one tab stop, Enter opens it,
              the address can be copied or opened in a new tab. «Удалить» sits above it. */}
          <a
            className="listing-card__link"
            title="Открыть объявление"
            {...linkTo(`/listings/${item.id}`)}
          >
            {item.title}
          </a>
        </h2>
        {item.description && (
          <p className="listing-card__description">{item.description}</p>
        )}
        <small className="listing-card__meta">
          <a
            className="card-link"
            title={`Все объявления: ${item.category}`}
            {...linkTo(feedHref({ category: item.category }))}
          >
            {item.category}
          </a>
          {" · "}
          <a
            className="card-link"
            title={`Искать ${item.brand}`}
            {...linkTo(feedHref({ q: item.brand }))}
          >
            {item.brand}
          </a>
          {" · "}
          {conditions[item.condition]}
          {item.source === "synthetic" && " · тестовое объявление"}
        </small>
        {showSeller && item.seller && (
          <a
            className="listing-card__seller"
            {...linkTo(`/sellers/${item.seller.id}`)}
          >
            <span className="listing-card__avatar" aria-hidden="true">
              <Avatar url={item.seller.avatar_url} size={14} />
            </span>
            {item.seller.display_name}
            {item.seller.city && ` · ${item.seller.city}`}
          </a>
        )}
        <footer className="listing-card__footer">
          <span>
            {item.market_price === null
              ? "Оценки нет: мало похожих"
              : `Оценка ${money(item.market_price)}`}
          </span>
          {remove && (
            <button
              type="button"
              className="link link--danger"
              onClick={remove}
            >
              Удалить
            </button>
          )}
        </footer>
      </div>
    </article>
  );
}
