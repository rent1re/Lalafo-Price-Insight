import { useEffect, useRef, useState, type ReactNode } from "react";
import { conditions, labels, type Label } from "../../entities";
import { CameraIcon, ChevronIcon, SearchIcon } from "../../shared/ui/icons";

export const sorts = {
  new: "Сначала новые",
  cheap: "Сначала дешевле",
  expensive: "Сначала дороже",
};
export type Sort = keyof typeof sorts;
type ConditionKey = keyof typeof conditions;

// Every value is a string, as in the address bar; "" means «not set».
export type FilterValue = {
  q: string;
  category: string;
  label: Label | "";
  condition: ConditionKey | "";
  price_min: string;
  price_max: string;
  sort: Sort | "";
};

export const EMPTY: FilterValue = {
  q: "",
  category: "",
  label: "",
  condition: "",
  price_min: "",
  price_max: "",
  sort: "",
};

// Text fields (search, price) apply themselves after a short pause in typing or on Enter;
// the selects apply at once. Categories are chosen in the CategoryBar above.
export function Filters({
  value,
  change,
  byPhoto,
}: {
  value: FilterValue;
  change: (next: FilterValue, typing?: boolean) => void;
  // Set only when photo search is on (/api/health): shows the camera button.
  byPhoto?: (file: File) => void;
}) {
  const file = useRef<HTMLInputElement>(null);
  const [typed, setTyped] = useState({
    q: value.q,
    price_min: value.price_min,
    price_max: value.price_max,
  });
  useEffect(
    () =>
      setTyped({
        q: value.q,
        price_min: value.price_min,
        price_max: value.price_max,
      }),
    [value.q, value.price_min, value.price_max],
  );
  const pending =
    typed.q !== value.q ||
    typed.price_min !== value.price_min ||
    typed.price_max !== value.price_max;
  useEffect(() => {
    if (!pending) return;
    const timer = setTimeout(() => change({ ...value, ...typed }, true), 450);
    return () => clearTimeout(timer);
  }, [typed, pending, value, change]);
  const price = (key: "price_min" | "price_max") => ({
    value: typed[key],
    onChange: (e: React.ChangeEvent<HTMLInputElement>) =>
      setTyped({ ...typed, [key]: e.target.value.replace(/\D/g, "") }),
  });
  return (
    <form
      className="filters"
      role="search"
      onSubmit={(e) => {
        e.preventDefault();
        change({ ...value, ...typed });
      }}
    >
      <div
        className={
          "filters__search" + (byPhoto ? " filters__search--photo" : "")
        }
      >
        <SearchIcon size={20} />
        <input
          type="search"
          value={typed.q}
          onChange={(e) => setTyped({ ...typed, q: e.target.value })}
          placeholder="Поиск по названию товара"
          aria-label="Поиск по названию товара"
        />
        {byPhoto && (
          <>
            <button
              type="button"
              className="filters__photo"
              aria-label="Найти по фото"
              title="Найти по фото"
              onClick={() => file.current?.click()}
            >
              <CameraIcon size={22} />
            </button>
            <input
              ref={file}
              type="file"
              accept="image/*"
              hidden
              onChange={(e) => {
                const chosen = e.target.files?.[0];
                e.target.value = ""; // the same photo again is a new search
                if (chosen) byPhoto(chosen);
              }}
            />
          </>
        )}
      </div>
      <div className="filters__price" role="group" aria-label="Цена, сом">
        <input
          inputMode="numeric"
          placeholder="Цена от"
          aria-label="Цена от, сом"
          {...price("price_min")}
        />
        <span aria-hidden="true">–</span>
        <input
          inputMode="numeric"
          placeholder="до, сом"
          aria-label="Цена до, сом"
          {...price("price_max")}
        />
      </div>
      <Select
        label="Состояние"
        value={value.condition}
        all="Состояние: любое"
        options={conditions}
        pick={(condition) =>
          change({ ...value, condition: condition as ConditionKey | "" })
        }
      />
      <Select
        label="Оценка цены"
        value={value.label}
        all="Оценка цены: все"
        options={labels}
        pick={(label) => change({ ...value, label: label as Label | "" })}
      />
      <Select
        label="Сортировка"
        value={value.sort || "new"}
        options={sorts}
        pick={(sort) =>
          change({ ...value, sort: sort === "new" ? "" : (sort as Sort) })
        }
      />
      {/* Enter in a price field submits the form */}
      <button type="submit" hidden />
    </form>
  );
}

function Select({
  label,
  value,
  all,
  options,
  pick,
}: {
  label: string;
  value: string;
  all?: string;
  options: Record<string, string>;
  pick: (value: string) => void;
}): ReactNode {
  return (
    <label className="select">
      <select
        value={value}
        aria-label={label}
        onChange={(e) => pick(e.target.value)}
      >
        {all && <option value="">{all}</option>}
        {Object.entries(options).map(([k, v]) => (
          <option key={k} value={k}>
            {v}
          </option>
        ))}
      </select>
      <ChevronIcon size={18} />
    </label>
  );
}
