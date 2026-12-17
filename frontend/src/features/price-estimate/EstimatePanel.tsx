import {
  conditions,
  dataNotes,
  type Draft,
  type Estimate,
} from "../../entities";
import { money } from "../../shared/ui/Price";
import { MarketScale } from "../../shared/ui/MarketScale";
import { AlertIcon, TrendIcon } from "../../shared/ui/icons";
import type { EstimateState } from "./useEstimatePrice";

// «Оценка рынка» from the Create Listing frame in Figma, with the states the mockup does not draw:
// nothing to estimate yet, counting, little data, no data (503) and a network error.
export function EstimatePanel({
  state,
  draft,
  price,
  choose,
}: {
  state: EstimateState;
  draft: Draft;
  price?: number;
  choose: (price: number) => void;
}) {
  const subtitle = [
    draft.title.trim() || draft.brand.trim(),
    conditions[draft.condition],
  ]
    .filter(Boolean)
    .join(" · ");
  const shown =
    state.status === "ready"
      ? state.estimate
      : state.status === "loading"
        ? state.previous
        : undefined;
  return (
    <section
      className={
        "estimate" + (state.status === "loading" ? " estimate--busy" : "")
      }
      aria-label="Оценка рынка"
      aria-live="polite"
      aria-busy={state.status === "loading"}
    >
      <header className="estimate__head">
        <span className="estimate__icon" aria-hidden="true">
          <TrendIcon size={22} />
        </span>
        <span>
          <b>Оценка рынка</b>
          {subtitle && state.status !== "idle" && <small>{subtitle}</small>}
        </span>
        {state.status === "loading" && (
          <small className="estimate__status" role="status">
            Считаем…
          </small>
        )}
      </header>

      {state.status === "idle" && (
        <p className="estimate__note">
          Укажите категорию и бренд — покажем среднюю цену и диапазон похожих
          объявлений.
        </p>
      )}
      {state.status === "unavailable" && (
        <p className="estimate__note">
          Нет данных: похожих объявлений меньше трёх, честно оценить цену не из
          чего. Укажите модель и память в названии, например «iPhone 13 128 ГБ»,
          или назначьте цену сами.
        </p>
      )}
      {state.status === "error" && (
        <div className="estimate__error" role="alert">
          <AlertIcon size={20} />
          <span>{state.message}</span>
          <button type="button" className="link" onClick={state.retry}>
            Повторить
          </button>
        </div>
      )}
      {state.status === "loading" && !shown && (
        <div className="skeleton estimate__skeleton" aria-hidden="true">
          <i />
          <i />
          <i />
        </div>
      )}
      {shown && <Numbers estimate={shown} price={price} choose={choose} />}
    </section>
  );
}

function Numbers({
  estimate,
  price,
  choose,
}: {
  estimate: Estimate;
  price?: number;
  choose: (price: number) => void;
}) {
  return (
    <>
      <div className="market__row">
        <div>
          <small>Средняя цена</small>
          <b>{money(estimate.market_price)}</b>
        </div>
        <div>
          <small>Рекомендуемый диапазон</small>
          <b className="market__range">
            {money(estimate.range_min).replace(" сом", "")}–
            {money(estimate.range_max)}
          </b>
        </div>
      </div>
      <MarketScale
        market={estimate.market_price}
        fairMin={estimate.fair_min}
        fairMax={estimate.fair_max}
        price={price}
        label={estimate.label}
      />
      {estimate.match === "brand" ? (
        <p className="estimate__low">
          Оценка приблизительная: в этой категории цену считаем по бренду и
          состоянию, без модели ({estimate.sample_size} объявлений), разброс
          большой. Ориентируйтесь на диапазон.
        </p>
      ) : (
        estimate.confidence === "low" && (
          <p className="estimate__low">
            Мало данных, оценка приблизительная: всего {estimate.sample_size}{" "}
            похожих объявления. Ориентируйтесь на диапазон.
          </p>
        )
      )}
      <div className="estimate__actions">
        <button
          type="button"
          className="chip"
          onClick={() => choose(estimate.market_price)}
        >
          Средняя · {money(estimate.market_price)}
        </button>
        <button
          type="button"
          className="chip"
          onClick={() => choose(estimate.quick_sale_price)}
          title="Нижняя граница диапазона: дешевле трёх из четырёх похожих объявлений"
        >
          Быстрая продажа · {money(estimate.quick_sale_price)}
        </button>
      </div>
      <p className="estimate__note">
        Ориентир по похожим объявлениям.{" "}
        {estimate.data_source === "demo"
          ? `${dataNotes.demo}: цены условные.`
          : `${dataNotes.real}.`}
      </p>
      {estimate.similar.length > 0 && (
        <details className="similar">
          <summary>Похожие объявления ({estimate.similar.length})</summary>
          <ul>
            {estimate.similar.map((s, i) => (
              <li key={i}>
                {s.source_url ? (
                  <a
                    href={s.source_url}
                    target="_blank"
                    rel="noreferrer noopener"
                  >
                    {s.title}
                  </a>
                ) : (
                  s.title
                )}{" "}
                — {money(s.price)}
              </li>
            ))}
          </ul>
        </details>
      )}
    </>
  );
}
