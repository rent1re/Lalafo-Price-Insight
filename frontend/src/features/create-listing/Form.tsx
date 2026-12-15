import { useState } from "react";
import { api } from "../../api";
import { conditions, type Draft } from "../../entities";
import { useEstimatePrice } from "../price-estimate/useEstimatePrice";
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
  const [busy, wait] = useState(false);
  const estimate = useEstimatePrice(data);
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
        const price = Number(new FormData(e.currentTarget).get("price"));
        wait(true);
        try {
          await api.create({ ...data, price });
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
      <aside aria-live="polite">
        {typeof estimate === "string" ? (
          estimate
        ) : (
          <>
            <strong>Оценка • {money(estimate.market_price)}</strong>
            <br />
            {money(estimate.range_min)} — {money(estimate.range_max)} · Примеров{" "}
            {estimate.sample_size}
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
        />
      </label>
      {error && <p role="alert">{error}</p>}
      <button disabled={busy}>Опубликовать</button>
    </form>
  );
}
