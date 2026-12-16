import { photoSrc } from "../../api";
import { labels, conditions, type Listing } from "../../entities";
import { money } from "../../shared/ui/Price";
import { ListingMedia } from "../../shared/ui/ListingMedia";

export function Card({ item, remove }: { item: Listing; remove?: () => void }) {
  return (
    <article className="listing-card">
      <ListingMedia
        category={item.category}
        photo={item.photo_url ? photoSrc(item.photo_url) : ""}
        alt={item.title}
      />
      <div className="listing-card__body">
        <span className={`badge ${item.label}`}>{labels[item.label]}</span>
        <strong className="listing-card__price">{money(item.price)}</strong>
        <h2 className="listing-card__title">{item.title}</h2>
        {item.description && (
          <p className="listing-card__description">{item.description}</p>
        )}
        <small className="listing-card__meta">
          {item.category} · {conditions[item.condition]}
          {item.source === "synthetic" && " · тестовое объявление"}
        </small>
        <footer className="listing-card__footer">
          <span>Оценка {money(item.market_price)}</span>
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
