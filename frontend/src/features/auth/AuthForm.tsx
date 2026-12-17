import { useState } from "react";
import { api, HttpError, NetworkError } from "../../api";
import { session } from "../../shared/session";
import type { User } from "../../entities";
import { AlertIcon, EyeIcon } from "../../shared/ui/icons";

const MIN_PASSWORD = 8;

type Errors = {
  form?: string; // banner above the fields
  email?: string;
  password?: string;
  display_name?: string;
  offline?: boolean;
  bothInvalid?: boolean; // wrong email or password: both fields are marked
};

// Login and registration per the KAN-56 frames in Figma: a dark promo panel on desktop,
// the form in a white card, field errors under the fields and a banner for wrong credentials.
export function AuthForm({
  notice,
  done,
}: {
  notice?: string;
  done: (user: User, registered: boolean) => void;
}) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [errors, setErrors] = useState<Errors>({});
  const [busy, wait] = useState(false);
  const [shown, show] = useState(false);
  const registering = mode === "register";

  const submit = async (form: HTMLFormElement) => {
    const f = new FormData(form);
    const email = String(f.get("email")).trim();
    const password = String(f.get("password"));
    const name = String(f.get("display_name") ?? "").trim();
    const local: Errors = {};
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email))
      local.email = "Введите email, например name@example.com";
    if (!password) local.password = "Введите пароль";
    else if (registering && password.length < MIN_PASSWORD)
      local.password = `Пароль короче ${MIN_PASSWORD} символов`;
    if (registering && (name.length < 2 || name.length > 50))
      local.display_name = "Имя должно быть от 2 до 50 символов";
    if (Object.keys(local).length) return setErrors(local);
    wait(true);
    setErrors({});
    try {
      if (registering) await api.register(email, password, name);
      const { access_token, user } = await api.login(email, password);
      session.set({ token: access_token, user });
      done(user, registering);
    } catch (e) {
      wait(false);
      if (e instanceof NetworkError)
        return setErrors({ form: e.message, offline: true });
      const status = e instanceof HttpError ? e.status : 0;
      if (status === 409) return setErrors({ email: "Этот email уже занят" });
      if (status === 401)
        return setErrors({
          form: "Неверный email или пароль",
          bothInvalid: true,
        });
      setErrors({ form: (e as Error).message });
    }
  };

  const invalid = (field: "email" | "password" | "display_name") =>
    Boolean(errors[field] || (errors.bothInvalid && field !== "display_name"));
  const hintId = (field: string) => `${field}-hint`;

  return (
    <div className="auth">
      <section className="auth__promo" aria-hidden="true">
        <small>Price Insight</small>
        <h2>Объявления с понятной ценой</h2>
        <p>Размещайте товары и ориентируйтесь на рыночные предложения.</p>
        <div className="auth__demo">
          <b>Оценка стоимости</b>
          <i className="auth__bar" />
          <span className="auth__row auth__row--below">Ниже рынка</span>
          <span className="auth__row auth__row--fair">Рыночная цена</span>
          <span className="auth__row auth__row--over">Выше рынка</span>
        </div>
      </section>
      <form
        className="auth__card"
        noValidate
        onSubmit={(e) => {
          e.preventDefault();
          submit(e.currentTarget);
        }}
      >
        <h1>{registering ? "Регистрация" : "Вход"}</h1>
        <p className="auth__subtitle">
          {registering ? "Создайте аккаунт" : "Войдите в свой аккаунт"}
        </p>
        {notice && !errors.form && <p className="auth__notice">{notice}</p>}
        {errors.form && (
          <p className="auth__banner" role="alert">
            <AlertIcon size={18} />
            <span>{errors.form}</span>
            {errors.offline && (
              <button type="submit" className="link" disabled={busy}>
                Повторить
              </button>
            )}
          </p>
        )}
        {registering && (
          <label>
            Имя для объявлений
            <input
              name="display_name"
              maxLength={50}
              autoComplete="name"
              placeholder="Например, Анна К."
              aria-invalid={invalid("display_name")}
              aria-describedby={hintId("display_name")}
            />
            <small
              id={hintId("display_name")}
              className={errors.display_name ? "field-error" : "auth__hint"}
            >
              {errors.display_name ?? "Его увидят покупатели, почту — нет"}
            </small>
          </label>
        )}
        <label>
          Email
          <input
            name="email"
            type="email"
            autoComplete="email"
            placeholder="name@example.com"
            aria-invalid={invalid("email")}
            aria-describedby={errors.email ? hintId("email") : undefined}
          />
          {errors.email && (
            <small id={hintId("email")} className="field-error">
              {errors.email}
            </small>
          )}
        </label>
        <label>
          Пароль
          <span className="password-input">
            <input
              name="password"
              type={shown ? "text" : "password"}
              autoComplete={registering ? "new-password" : "current-password"}
              placeholder="Введите пароль"
              aria-invalid={invalid("password")}
              aria-describedby={
                registering || errors.password ? hintId("password") : undefined
              }
            />
            <button
              type="button"
              className="password-input__toggle"
              aria-label={shown ? "Скрыть пароль" : "Показать пароль"}
              aria-pressed={shown}
              onClick={() => show(!shown)}
            >
              <EyeIcon size={20} off={shown} />
            </button>
          </span>
          {(registering || errors.password) && (
            <small
              id={hintId("password")}
              className={errors.password ? "field-error" : "auth__hint"}
            >
              {errors.password ?? `Не менее ${MIN_PASSWORD} символов`}
            </small>
          )}
        </label>
        <button className="auth__submit" disabled={busy}>
          {busy ? "Подождите…" : registering ? "Зарегистрироваться" : "Войти"}
        </button>
        <button
          type="button"
          className="link auth__switch"
          onClick={() => {
            setMode(registering ? "login" : "register");
            setErrors({});
          }}
        >
          {registering
            ? "Уже есть аккаунт? Войти"
            : "Нет аккаунта? Зарегистрироваться"}
        </button>
      </form>
    </div>
  );
}
