import { useState } from "react";
import { api, NetworkError } from "../../api";
import { session } from "../../shared/session";
import type { User } from "../../entities";

export function AuthForm({
  notice,
  done,
}: {
  notice?: string;
  done: (user: User) => void;
}) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [error, fail] = useState("");
  const [offline, setOffline] = useState(false);
  const [busy, wait] = useState(false);
  const registering = mode === "register";
  return (
    <form
      onSubmit={async (e) => {
        e.preventDefault();
        const f = new FormData(e.currentTarget);
        const email = String(f.get("email"));
        const password = String(f.get("password"));
        const name = String(f.get("display_name") ?? "").trim();
        wait(true);
        fail("");
        setOffline(false);
        try {
          if (registering) await api.register(email, password, name);
          const { access_token, user } = await api.login(email, password);
          session.set({ token: access_token, user });
          done(user);
        } catch (e) {
          fail((e as Error).message);
          setOffline(e instanceof NetworkError);
          wait(false);
        }
      }}
    >
      {notice && <p>{notice}</p>}
      {registering && (
        <label>
          Имя для объявлений
          <input
            name="display_name"
            required
            minLength={2}
            maxLength={50}
            autoComplete="name"
            placeholder="Например, Анна К."
          />
        </label>
      )}
      <label>
        Email
        <input name="email" type="email" required autoComplete="email" />
      </label>
      <label>
        Пароль
        <input
          name="password"
          type="password"
          required
          minLength={registering ? 8 : undefined}
          autoComplete={registering ? "new-password" : "current-password"}
        />
      </label>
      {registering && (
        <small>
          Пароль не короче 8 символов. Имя увидят покупатели, почту — нет.
        </small>
      )}
      {error && (
        <p role="alert">
          {error}
          {offline && (
            <>
              {" "}
              <button type="submit" className="link" disabled={busy}>
                Повторить
              </button>
            </>
          )}
        </p>
      )}
      <button disabled={busy}>
        {registering ? "Зарегистрироваться" : "Войти"}
      </button>
      <button
        type="button"
        className="link"
        onClick={() => {
          setMode(registering ? "login" : "register");
          fail("");
        }}
      >
        {registering ? "Уже есть аккаунт? Войти" : "Нет аккаунта? Регистрация"}
      </button>
    </form>
  );
}
