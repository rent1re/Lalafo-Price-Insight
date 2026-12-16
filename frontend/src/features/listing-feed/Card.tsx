import { photoSrc } from "../../api";
import { labels, conditions, type Listing } from "../../entities";
import { money } from "../../shared/ui/Price";
export function Card({ item, remove }: { item: Listing; remove?: () => void }) {
  return (
    <article className="listing-card">
      {item.photo_url && (
        <img
          className="listing-photo"
          src={photoSrc(item.photo_url)}
          alt={item.title}
          loading="lazy"
        />
      )}
      <small>
        {item.category} · {item.brand} · {conditions[item.condition]}
        {item.source === "synthetic" && " · тестовое объявление"}
        {item.source === "lalafo" && item.source_url && (
          <>
            {" · "}
            <a href={item.source_url} target="_blank" rel="noreferrer noopener">
              объявление на Lalafo
            </a>
          </>
        )}
      </small>
      <h2>{item.title}</h2>
      <p>{item.description}</p>
      <strong>{money(item.price)}</strong>{" "}
      <span className={`badge ${item.label}`}>{labels[item.label]}</span>
      <footer>
        Оценка {money(item.market_price)}
        {remove && (
          <button className="link" onClick={remove}>
            Удалить
          </button>
        )}
      </footer>
    </article>
  );
}
