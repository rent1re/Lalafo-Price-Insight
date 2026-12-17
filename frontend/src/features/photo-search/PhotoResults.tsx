import { useEffect, useState } from "react";
import { api, HttpError, NetworkError } from "../../api";
import type { PhotoMatch } from "../../entities";
import { compressPhoto, PhotoError } from "../../shared/image";
import { AlertIcon, CameraIcon, CloseIcon } from "../../shared/ui/icons";
import { Card } from "../listing-feed/Card";

type State =
  | { status: "loading" }
  | { status: "done"; items: PhotoMatch[] }
  | { status: "error"; message: string };

function explain(e: unknown) {
  if (e instanceof PhotoError || e instanceof NetworkError)
    return (e as Error).message;
  if (e instanceof HttpError) {
    if (e.code === "too_many_searches")
      return "Слишком много поисков подряд. Попробуйте через минуту.";
    if (e.status === 404) return "Поиск по фото сейчас выключен.";
    if (e.status === 422) return e.message;
  }
  return "Не удалось найти похожие. Попробуйте ещё раз.";
}

// «Похоже на ваше фото»: the chosen photo, then the closest listings instead of the feed.
// The photo never leaves the page except as the search request; it is not saved.
export function PhotoResults({
  file,
  another,
  close,
}: {
  file: File;
  another: () => void;
  close: () => void;
}) {
  const [preview, setPreview] = useState("");
  const [state, setState] = useState<State>({ status: "loading" });
  const [attempt, retry] = useState(0);
  useEffect(() => {
    const url = URL.createObjectURL(file);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);
  useEffect(() => {
    const abort = new AbortController();
    setState({ status: "loading" });
    compressPhoto(file)
      .then((blob) => api.searchByPhoto(blob, abort.signal))
      .then((items) => setState({ status: "done", items }))
      .catch((e) => {
        if ((e as Error).name !== "AbortError")
          setState({ status: "error", message: explain(e) });
      });
    return () => abort.abort();
  }, [file, attempt]);

  return (
    <section className="photo-search" aria-labelledby="photo-search-title">
      <div className="photo-search__head">
        {preview && (
          <img
            className="photo-search__preview"
            src={preview}
            alt="Ваше фото"
          />
        )}
        <div className="photo-search__text">
          <h2 id="photo-search-title">Похоже на ваше фото</h2>
          <p role="status">
            {state.status === "loading"
              ? "Ищем похожие объявления…"
              : state.status === "done"
                ? state.items.length
                  ? "Сначала самые похожие. Фото никуда не сохраняется."
                  : ""
                : ""}
          </p>
        </div>
        <div className="photo-search__actions">
          <button type="button" className="button--secondary" onClick={another}>
            <CameraIcon size={20} /> Другое фото
          </button>
          <button
            type="button"
            className="icon-button"
            aria-label="Закрыть поиск по фото"
            title="Закрыть"
            onClick={close}
          >
            <CloseIcon size={22} />
          </button>
        </div>
      </div>
      {state.status === "loading" ? (
        <div className="feed-grid" aria-hidden="true">
          {Array.from({ length: 4 }, (_, i) => (
            <div className="skeleton" key={i}>
              <i />
              <i />
              <i />
              <i />
              <i />
            </div>
          ))}
        </div>
      ) : state.status === "error" ? (
        <section className="state" role="alert">
          <span className="state__icon state__icon--error">
            <AlertIcon size={32} />
          </span>
          <h2>Не получилось</h2>
          <p>{state.message}</p>
          <button type="button" onClick={() => retry((n) => n + 1)}>
            Повторить
          </button>
        </section>
      ) : state.items.length === 0 ? (
        <section className="state">
          <span className="state__icon">
            <CameraIcon size={32} />
          </span>
          <h2>Похожих объявлений нет</h2>
          <p>Попробуйте другое фото: вещь крупно, при хорошем свете.</p>
          <button type="button" className="button--secondary" onClick={close}>
            К ленте
          </button>
        </section>
      ) : (
        <div className="feed-grid">
          {state.items.map((item) => (
            <Card key={item.id} item={item} />
          ))}
        </div>
      )}
    </section>
  );
}
