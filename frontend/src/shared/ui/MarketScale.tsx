import { labels, type Label } from "../../entities";
import { money } from "./Price";

// The bar runs from 70% to 130% of the market price. Its zones use the same ±15% thresholds
// as the badge (display only: the label itself always comes from the API).
export function MarketScale({
  market,
  price,
  label,
}: {
  market: number;
  price?: number;
  label?: Label;
}) {
  const position =
    price === undefined
      ? undefined
      : Math.min(100, Math.max(0, ((price / market - 0.7) / 0.6) * 100));
  return (
    <>
      <div
        className="market__bar"
        role="img"
        aria-label={
          price !== undefined && label
            ? `${labels[label]}: ${money(price)} при рыночной ${money(market)}`
            : `Рыночная цена ${money(market)}`
        }
      >
        {position !== undefined && <span style={{ left: `${position}%` }} />}
      </div>
      <div className="market__scale" aria-hidden="true">
        <span>ниже</span>
        <span>в рынке</span>
        <span>выше</span>
      </div>
    </>
  );
}
