import { useEffect, useState } from "react";
import { api } from "../api";
import type { MyProfile } from "../entities";
import { navigate } from "../shared/router";
import { AlertIcon } from "../shared/ui/icons";

// The same limits as the API; the server still checks them and its message is shown as is.
const LIMITS = { display_name: 50, city: 50, about: 300 };

export function ProfilePage({ saved }: { saved: (me: MyProfile) => void }) {
  const [me, setMe] = useState<MyProfile>();
  const [loadError, setLoadError] = useState("");
  const [attempt, retry] = useState(0);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [about, setAbout] = useState("");
  useEffect(() => {
    let live = true;
    setLoadError("");
    api
      .me()
      .then((p) => {
        if (!live) return;
        setMe(p);
        setAbout(p.about);
      })
      .catch((e) => live && setLoadError((e as Error).message));
    return () => {
      live = false;
    };
  }, [attempt]);

  if (loadError)
    return (
      <section className="state" role="alert">
        <span className="state__icon state__icon--error">
          <AlertIcon size={32} />
        </span>
        <h2>Не удалось загрузить профиль</h2>
        <p>{loadError}</p>
        <button type="button" onClick={() => retry((n) => n + 1)}>
          Повторить
        </button>
      </section>
    );
  if (!me)
    return (
      <p className="loading-note" role="status">
        Загружаем профиль…
      </p>
    );
  return (
    <form
      className="profile-form"
      onSubmit={async (e) => {
        e.preventDefault();
        const f = new FormData(e.currentTarget);
        const draft = {
          display_name: String(f.get("display_name")).trim(),
          city: String(f.get("city")).trim(),
          about: about.trim(),
        };
        // Spaces only pass the browser's «required»: say it in words before the API answers 422.
        if (draft.display_name.length < 2)
          return setError("Имя должно быть от 2 до 50 символов");
        setBusy(true);
        setError("");
        try {
          const next = await api.updateProfile(draft);
          saved(next);
          navigate(`/sellers/${next.id}`, true);
        } catch (e) {
          setError((e as Error).message);
          setBusy(false);
        }
      }}
    >
      <p className="profile-form__note">
        Эти данные видят покупатели на вашей странице и в объявлениях. Почта
        остаётся скрытой.
      </p>
      <label>
        Имя для объявлений
        <input
          name="display_name"
          defaultValue={me.display_name}
          required
          minLength={2}
          maxLength={LIMITS.display_name}
          autoComplete="name"
        />
      </label>
      <label>
        Город <small>необязательно</small>
        <input
          name="city"
          defaultValue={me.city}
          maxLength={LIMITS.city}
          autoComplete="address-level2"
          placeholder="Например, Бишкек"
        />
      </label>
      <label>
        О себе <small>необязательно</small>
        <textarea
          name="about"
          value={about}
          onChange={(e) => setAbout(e.target.value)}
          maxLength={LIMITS.about}
          rows={4}
        />
        <small className="profile-form__count">
          {about.length} / {LIMITS.about}
        </small>
      </label>
      {error && (
        <p className="field-error" role="alert">
          {error}
        </p>
      )}
      <div className="profile-form__actions">
        <button disabled={busy}>{busy ? "Сохраняем…" : "Сохранить"}</button>
        <button
          type="button"
          className="button--secondary"
          onClick={() => navigate(`/sellers/${me.id}`)}
        >
          Отмена
        </button>
      </div>
    </form>
  );
}
