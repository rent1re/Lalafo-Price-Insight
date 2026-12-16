import { labels, conditions, type Listing } from "../../entities";
import { money } from "../../shared/ui/Price";
export function Card({ item, remove }: { item: Listing; remove: () => void }) {
  return (
    <article className="listing-card">
      <small>
        {item.category} · {item.brand} · {conditions[item.condition]}
      </small>
      <h2>{item.title}</h2>
      <p>{item.description}</p>
      <strong>{money(item.price)}</strong>{" "}
      <span className={`badge ${item.label}`}>{labels[item.label]}</span>
      <footer>
        Оценка {money(item.market_price)}
        <button className="link" onClick={remove}>
          Удалить
        </button>
      </footer>
    </article>
  );
}
