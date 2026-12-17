import type { CSSProperties } from "react";
import { labels, type Label } from "../../entities";
import { money } from "./Price";

// A fixed scale from 50% to 150% of the market price, so the same price is always in the same
// place. The «рыночная» zone runs from fairMin to fairMax: both come from the API (the domain
// PriceLabeler), the thresholds are not repeated here. The marker keeps its place while a new
// estimate loads and glides to the next one (CSS transition), so it never blinks or jumps.
// An API without fair_min/fair_max (an older deploy) gets the scale without the zone.
const FROM = 0.5;
const TO = 1.5;

function at(value: number, market: number) {
  return ((value / market - FROM) / (TO - FROM)) * 100;
}

export function MarketScale({
  market,
  fairMin,
  fairMax,
  price,
  label,
}: {
  market: number;
  fairMin?: number;
  fairMax?: number;
  price?: number;
  label?: Label | null;
}) {
  const zone = fairMin !== undefined && fairMax !== undefined;
  const lo = zone ? Math.max(0, at(fairMin, market)) : 50;
  const hi = zone ? Math.min(100, at(fairMax, market)) : 50;
  const raw = price === undefined ? undefined : at(price, market);
  const position =
    raw === undefined ? undefined : Math.min(100, Math.max(0, raw));
  const out =
    raw === undefined ? "" : raw < 0 ? "low" : raw > 100 ? "high" : "";
  return (
    <div
      className="scale"
      style={{ "--lo": `${lo}%`, "--hi": `${hi}%` } as CSSProperties}
    >
      {zone && (
        <div className="scale__zones" aria-hidden="true">
          <span>ниже рынка</span>
          <span>рыночная</span>
          <span>выше рынка</span>
        </div>
      )}
      <div
        className="scale__bar"
        role="img"
        aria-label={
          (price !== undefined && label
            ? `${labels[label]}: ${money(price)}. `
            : "") +
          (zone
            ? `Рыночная цена от ${money(fairMin)} до ${money(fairMax)}`
            : `Рыночная цена ${money(market)}`)
        }
      >
        <i className="scale__market" />
        {position !== undefined && (
          <span
            className={"scale__marker" + (out ? ` scale__marker--${out}` : "")}
            style={{ left: `${position}%` }}
          />
        )}
      </div>
      {zone && (
        <div className="scale__ticks" aria-hidden="true">
          <span style={{ left: `${lo}%` }}>{money(fairMin)}</span>
          <span style={{ left: `${hi}%` }}>{money(fairMax)}</span>
        </div>
      )}
      {out && (
        <small className="scale__out">
          {out === "low"
            ? "Цена ниже половины рыночной"
            : "Цена выше рыночной в полтора раза и больше"}
        </small>
      )}
    </div>
  );
}
