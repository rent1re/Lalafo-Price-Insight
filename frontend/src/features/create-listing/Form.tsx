import { useEffect, useState } from "react";
import { linkTo } from "../../shared/router";
import { api, HttpError } from "../../api";
import { conditions, hints, type Draft } from "../../entities";
import { useEstimatePrice } from "../price-estimate/useEstimatePrice";
import { EstimatePanel } from "../price-estimate/EstimatePanel";
import { compressPhoto } from "../../shared/image";
import { money } from "../../shared/ui/Price";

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
  const [unverified, setUnverified] = useState(false);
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
  const ready = estimate.status === "ready" ? estimate.estimate : undefined;
  const label = valid ? ready?.label : undefined;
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
          setUnverified(e instanceof HttpError && e.code === "email_not_verified");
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
        <input
          required
          maxLength={80}
          placeholder={examples[data.category]?.[0] ?? "Например, Samsung"}
          {...field("brand")}
        />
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
          placeholder={
            examples[data.category]?.[1] ?? "Например, iPhone 17 Pro Max 256 ГБ"
          }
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
      <EstimatePanel
        state={estimate}
        draft={data}
        price={valid ? typed : undefined}
        choose={(p) => setPrice(String(p))}
      />
      <label>
        Ваша цена
        <span
          className={"price-input" + (label ? " price-input--" + label : "")}
        >
          <input
            name="price"
            type="number"
            inputMode="numeric"
            min="1"
            max="1000000000000"
            required
            value={price}
            onChange={(e) => setPrice(e.target.value)}
          />
          <span aria-hidden="true">сом</span>
        </span>
      </label>
      {label && ready && (
        <p className={"hint " + label} aria-live="polite">
          <b>{hints[label]}</b> · {difference(typed, ready.market_price)}
        </p>
      )}
      {error && (
        <p role="alert">
          {error}
          {unverified && (
            <>
              {" "}
              <a className="link" {...linkTo("/check-email")}>
                Отправить письмо ещё раз
              </a>
            </>
          )}
        </p>
      )}
      <button disabled={busy || compressing}>Опубликовать</button>
    </form>
  );
}

// Display only: the label itself always comes from the API.
// What to type for each category: the estimate needs the model (and memory) in the title;
// tyres, bicycles and strollers are estimated by brand and condition.
const examples: Record<string, [string, string]> = {
  Смартфоны: ["Например, Apple", "Например, iPhone 13 128 ГБ"],
  Ноутбуки: ["Например, Apple", "Например, MacBook Air M2 256 ГБ"],
  Наушники: ["Например, Apple", "Например, AirPods Pro 2"],
  Планшеты: ["Например, Apple", "Например, iPad 10 64 ГБ"],
  "Смарт-часы": ["Например, Apple", "Например, Apple Watch Series 9 45 мм"],
  "Игровые приставки": ["Например, Sony", "Например, PlayStation 5 Slim"],
  Шины: ["Например, Michelin", "Например, Шины Michelin 205/55 R16, 4 шт."],
  Велосипеды: ["Например, Trek", "Например, Велосипед Trek Marlin 7"],
  "Детские коляски": ["Например, Cybex", "Например, Коляска Cybex Priam"],
};

function difference(price: number, market: number) {
  const delta = price - market;
  if (delta === 0) return "Совпадает с оценкой";
  const percent = Math.round((Math.abs(delta) / market) * 100);
  return `На ${money(Math.abs(delta))} (${percent}%) ${delta < 0 ? "ниже" : "выше"} оценки`;
}
