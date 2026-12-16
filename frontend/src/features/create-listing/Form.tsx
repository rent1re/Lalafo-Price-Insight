import { useEffect, useState } from "react";
import { api } from "../../api";
import { conditions, dataNotes, hints, type Draft } from "../../entities";
import { useEstimatePrice } from "../price-estimate/useEstimatePrice";
import { compressPhoto } from "../../shared/image";
import { money } from "../../shared/ui/Price";
import { sourceHost } from "../../shared/url";

export function Form({
  categories,
  done,
}: {
  categories: string[];
  done: () => void;
}) {
  const [data, set] = useState<Draft>({
    category: categories[0],
    condition: "used",
    brand: "",
    title: "",
    description: "",
  });
  const [error, fail] = useState("");
  const [busy, wait] = useState(false);
  const [price, setPrice] = useState("");
  const [photo, setPhoto] = useState<Blob | null>(null);
  const [photoError, setPhotoError] = useState("");
  const [compressing, setCompressing] = useState(false);
  const [preview, setPreview] = useState("");
  useEffect(() => {
    if (!photo) {
      setPreview("");
      return;
    }
    const url = URL.createObjectURL(photo);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [photo]);
  const typed = Number(price);
  const valid = Number.isInteger(typed) && typed > 0 && typed <= 1e12;
  const estimate = useEstimatePrice(data, valid ? typed : undefined);
  const field = (key: keyof Draft) => ({
    value: data[key],
    onChange: (
      e: React.ChangeEvent<
        HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement
      >,
    ) => set({ ...data, [key]: e.target.value }),
  });
  return (
    <form
      onSubmit={async (e) => {
        e.preventDefault();
        wait(true);
        try {
          const photo_url = photo
            ? (await api.uploadPhoto(photo)).photo_url
            : "";
          await api.create({ ...data, price: typed, photo_url });
          done();
        } catch (e) {
          fail((e as Error).message);
          wait(false);
        }
      }}
    >
      <label>
        Категория
        <select {...field("category")}>
          {categories.map((c) => (
            <option key={c}>{c}</option>
          ))}
        </select>
      </label>
      <label>
        Бренд
        <input required maxLength={80} {...field("brand")} />
      </label>
      <label>
        Состояние
        <select {...field("condition")}>
          {Object.entries(conditions).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </select>
      </label>
      <label>
        Название
        <input
          required
          maxLength={160}
          placeholder="Например, iPhone 17 Pro Max 256 ГБ"
          {...field("title")}
        />
      </label>
      <label>
        Описание
        <textarea maxLength={4000} {...field("description")} />
      </label>
      <label>
        Фото (необязательно)
        <input
          type="file"
          accept="image/jpeg,image/png,image/webp"
          aria-describedby="photo-error"
          onChange={async (e) => {
            const file = e.target.files?.[0];
            setPhoto(null);
            setPhotoError("");
            if (!file) return;
            setCompressing(true);
            try {
              setPhoto(await compressPhoto(file));
            } catch (err) {
              setPhotoError((err as Error).message);
              e.target.value = "";
            } finally {
              setCompressing(false);
            }
          }}
        />
      </label>
      {compressing && <small>Сжимаем фото…</small>}
      {photoError && (
        <small id="photo-error" role="alert" className="field-error">
          {photoError}
        </small>
      )}
      {preview && (
        <img
          className="photo-preview"
          src={preview}
          alt="Предпросмотр фото объявления"
        />
      )}
      <aside aria-live="polite">
        {typeof estimate === "string" ? (
          estimate
        ) : (
          <>
            <strong>Оценка • {money(estimate.market_price)}</strong>
            <br />
            {money(estimate.range_min)} — {money(estimate.range_max)} · Примеров{" "}
            {estimate.sample_size}
            <br />
            Для быстрой продажи • {money(estimate.quick_sale_price)}{" "}
            <small>
              (дешевле трёх из четырёх похожих объявлений, нижняя граница
              диапазона)
            </small>
            <br />
            <button
              type="button"
              className="link"
              onClick={() => setPrice(String(estimate.market_price))}
            >
              Поставить рыночную
            </button>{" "}
            <button
              type="button"
              className="link"
              onClick={() => setPrice(String(estimate.quick_sale_price))}
            >
              Поставить для быстрой продажи
            </button>
            {estimate.data_source === "demo" && (
              <>
                <br />
                <small>{dataNotes.demo}: цены условные, не рыночные</small>
              </>
            )}
            {estimate.similar.length > 0 && (
              <details className="similar">
                <summary>
                  Похожие объявления ({estimate.similar.length})
                </summary>
                <ul>
                  {estimate.similar.map((s, i) => {
                    const host = sourceHost(s.source_url);
                    return (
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
                        {host && (
                          <>
                            {" "}
                            <span className="site-tag">{host}</span>
                          </>
                        )}
                      </li>
                    );
                  })}
                </ul>
              </details>
            )}
          </>
        )}
      </aside>
      <label>
        Ваша цена в сомах
        <input
          name="price"
          type="number"
          min="1"
          max="1000000000000"
          required
          value={price}
          onChange={(e) => setPrice(e.target.value)}
        />
      </label>
      {typeof estimate !== "string" && estimate.label && valid && (
        <p className={"hint " + estimate.label} aria-live="polite">
          <b>{hints[estimate.label]}</b>
          <br />
          {difference(typed, estimate.market_price)}
        </p>
      )}
      {error && <p role="alert">{error}</p>}
      <button disabled={busy || compressing}>Опубликовать</button>
    </form>
  );
}

// Display only: the label itself always comes from the API.
function difference(price: number, market: number) {
  const delta = price - market;
  if (delta === 0) return "Совпадает с оценкой";
  const percent = Math.round((Math.abs(delta) / market) * 100);
  return `На ${money(Math.abs(delta))} (${percent}%) ${delta < 0 ? "ниже" : "выше"} оценки`;
}
