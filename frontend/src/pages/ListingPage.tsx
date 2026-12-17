import { useEffect, useState } from "react";
import { api, HttpError, photoSrc } from "../api";
import { conditions, dataNotes, labels, type ListingDetail } from "../entities";
import { money } from "../shared/ui/Price";
import { ListingMedia } from "../shared/ui/ListingMedia";
import { MarketScale } from "../shared/ui/MarketScale";
import { deleteListing, useConfirm } from "../shared/ui/useConfirm";
import { AlertIcon, BackIcon, SearchIcon } from "../shared/ui/icons";
import { linkTo, navigate } from "../shared/router";
import { SellerCard } from "../features/seller/SellerCard";
import { ContactActions } from "../features/contact/ContactActions";
import { FavoriteButton } from "../features/favorites/FavoriteButton";

type State =
  | { status: "loading" }
  | { status: "missing" }
  | { status: "error"; message: string }
  | { status: "ready"; item: ListingDetail };

const confidence = { low: "низкая", medium: "средняя", high: "высокая" };

function BackLink() {
  return (
    <a className="back-link" {...linkTo("/")}>
      <BackIcon size={18} /> К ленте
    </a>
  );
}

export function ListingPage({ id }: { id: string }) {
  const [state, setState] = useState<State>({ status: "loading" });
  const [attempt, retry] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [confirm, dialog] = useConfirm();
  // «на сайте с …» lives in the seller profile: the listing carries only id, name and city.
  const [since, setSince] = useState<string>();
  const sellerId = state.status === "ready" ? state.item.seller?.id : undefined;
  useEffect(() => {
    let live = true;
    setSince(undefined);
    if (sellerId)
      api
        .seller(sellerId)
        .then((s) => live && setSince(s.created_at))
        .catch(() => undefined); // the block still shows the name and city
    return () => {
      live = false;
    };
  }, [sellerId]);
  useEffect(() => {
    let live = true;
    setState({ status: "loading" });
    api
      .listing(id)
      .then((item) => live && setState({ status: "ready", item }))
      .catch((e) => {
        if (!live) return;
        if (e instanceof HttpError && (e.status === 404 || e.status === 422))
          setState({ status: "missing" });
        else setState({ status: "error", message: (e as Error).message });
      });
    return () => {
      live = false;
    };
  }, [id, attempt]);
  useEffect(() => {
    if (state.status === "ready")
      document.title = `${state.item.title} · Price Insight`;
    return () => {
      document.title = "Lalafo · Оценка цены";
    };
  }, [state]);

  if (state.status === "loading")
    return (
      <>
        <BackLink />
        <div className="listing-page" aria-hidden="true">
          <div className="skeleton skeleton--media">
            <i />
          </div>
          <div className="skeleton">
            <i />
            <i />
            <i />
            <i />
            <i />
          </div>
        </div>
        <p className="loading-note" role="status">
          Загружаем объявление…
        </p>
      </>
    );
  if (state.status === "missing")
    return (
      <>
        <BackLink />
        <section className="state">
          <span className="state__icon">
            <SearchIcon size={32} />
          </span>
          <h2>Объявление не найдено</h2>
          <p>Возможно, его удалили или в ссылке ошибка.</p>
          <button type="button" onClick={() => navigate("/")}>
            К ленте
          </button>
        </section>
      </>
    );
  if (state.status === "error")
    return (
      <>
        <BackLink />
        <section className="state" role="alert">
          <span className="state__icon state__icon--error">
            <AlertIcon size={32} />
          </span>
          <h2>Не удалось загрузить объявление</h2>
          <p>{state.message}</p>
          <button type="button" onClick={() => retry((n) => n + 1)}>
            Повторить
          </button>
        </section>
      </>
    );

  const { item } = state;
  const details: [string, string][] = [
    ["Категория", item.category],
    ["Бренд", item.brand],
    ["Модель", item.model],
    ["Память", item.storage_gb ? `${item.storage_gb} ГБ` : ""],
    ["Состояние", conditions[item.condition]],
  ];
  const remove = async () => {
    if (!(await confirm(deleteListing(item.title)))) return;
    setBusy(true);
    setError("");
    try {
      await api.remove(item.id);
      navigate("/", true);
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  };

  return (
    <>
      {dialog}
      <nav className="breadcrumbs" aria-label="Хлебные крошки">
        <a {...linkTo("/")}>Объявления</a>
        <span aria-hidden="true">›</span>
        <a {...linkTo("/?category=" + encodeURIComponent(item.category))}>
          {item.category}
        </a>
        <span aria-hidden="true">›</span>
        <span aria-current="page">{item.title}</span>
      </nav>
      <article className="listing-page">
        <ListingMedia
          category={item.category}
          photo={item.photo_url ? photoSrc(item.photo_url) : ""}
          alt={item.title}
          large
        />
        <div className="listing-page__info">
          {item.label ? (
            <span className={`badge ${item.label}`}>{labels[item.label]}</span>
          ) : (
            <span className="badge none">Нет данных</span>
          )}
          <div className="listing-page__head">
            <h1 className="listing-page__title">{item.title}</h1>
            <FavoriteButton id={item.id} />
          </div>
          <strong className="listing-page__price">{money(item.price)}</strong>

          {item.range_min === null ? (
            <section className="market" aria-label="Рыночная оценка">
              <p>
                Похожих объявлений меньше трёх, поэтому рыночную цену не
                показываем — выдуманная цена хуже честного «мало данных».
              </p>
            </section>
          ) : (
            <section className="market" aria-label="Рыночная оценка">
              <div className="market__row">
                <div>
                  <small>Рыночная цена</small>
                  <b>{money(item.market_price)}</b>
                </div>
                <div>
                  <small>Типичный диапазон</small>
                  <b className="market__range">
                    {money(item.range_min).replace(" сом", "")}–
                    {money(item.range_max)}
                  </b>
                </div>
              </div>
              <MarketScale
                market={item.market_price}
                fairMin={item.fair_min}
                fairMax={item.fair_max}
                price={item.price}
                label={item.label}
              />
              <p>
                Для быстрой продажи: {money(item.quick_sale_price)}.{" "}
                {item.match === "brand"
                  ? `Оценка приблизительная: по бренду и состоянию, без модели (${item.sample_size} объявлений).`
                  : item.confidence === "low"
                    ? `Мало данных, оценка приблизительная: ${item.sample_size} похожих.`
                    : `Оценка по ${item.sample_size} похожим, надёжность ${confidence[item.confidence]}.`}{" "}
                {dataNotes[item.data_source]}.
              </p>
            </section>
          )}

          <dl className="facts">
            {details
              .filter(([, v]) => v)
              .map(([k, v]) => (
                <div key={k}>
                  <dt>{k}</dt>
                  <dd>{v}</dd>
                </div>
              ))}
          </dl>

          {item.seller && <SellerCard seller={item.seller} since={since} />}
          {!item.is_owner && item.source === "user" && (
            <ContactActions title={item.title} />
          )}

          {item.source_url && (
            <a
              className="source-link"
              href={item.source_url}
              target="_blank"
              rel="noreferrer noopener"
            >
              Источник
            </a>
          )}
          {item.is_owner && (
            <button
              type="button"
              className="button--danger"
              onClick={remove}
              disabled={busy}
            >
              {busy ? "Удаляем…" : "Удалить объявление"}
            </button>
          )}
          {error && <p role="alert">{error}</p>}
        </div>
      </article>

      <section className="listing-section">
        <h2>Описание</h2>
        <p className="listing-description">
          {item.description || "Продавец не добавил описание."}
        </p>
      </section>

      {item.similar.length > 0 && (
        <section className="listing-section">
          <h2>Похожие объявления</h2>
          <ul className="similar-list">
            {item.similar.map((s, i) => (
              <li key={i}>
                <span>{s.title}</span>
                <b>{money(s.price)}</b>
                {s.source_url && (
                  <a
                    href={s.source_url}
                    target="_blank"
                    rel="noreferrer noopener"
                  >
                    Источник
                  </a>
                )}
              </li>
            ))}
          </ul>
        </section>
      )}
    </>
  );
}
