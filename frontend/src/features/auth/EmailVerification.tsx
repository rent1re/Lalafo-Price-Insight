import { useEffect, useRef, useState } from "react";
import { api, HttpError } from "../../api";
import type { User } from "../../entities";
import { session } from "../../shared/session";
import { linkTo, navigate } from "../../shared/router";
import { AlertIcon, MailIcon } from "../../shared/ui/icons";

const WAIT = 60; // the backend allows one email a minute

// What a broken link means, in words, and what to do next.
const LINK_ERRORS: Record<string, [string, string]> = {
  token_expired: [
    "Ссылка устарела",
    "Ссылка действует 24 часа. Отправьте новое письмо — придёт свежая ссылка.",
  ],
  token_used: [
    "Ссылка уже использована",
    "Почта по ней уже подтверждена. Если вы вышли из аккаунта, просто войдите.",
  ],
  token_invalid: [
    "Ссылка недействительна",
    "Возможно, она скопирована не целиком. Откройте её из письма или отправьте новое.",
  ],
};

function useCountdown(start: number) {
  const [left, setLeft] = useState(start);
  useEffect(() => {
    if (left <= 0) return;
    const timer = setTimeout(() => setLeft(left - 1), 1000);
    return () => clearTimeout(timer);
  }, [left]);
  return [left, setLeft] as const;
}

// After registration and from the header banner: «Проверьте почту» with «Отправить ещё раз».
export function CheckEmail({
  user,
  required,
  verified,
}: {
  user: User;
  required: boolean;
  verified: (user: User) => void;
}) {
  const [left, setLeft] = useCountdown(WAIT);
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const resend = async () => {
    setBusy(true);
    setError("");
    setNote("");
    try {
      await api.resendVerification();
      setNote("Письмо отправлено. Ссылка из прошлого письма тоже работает.");
      setLeft(WAIT);
    } catch (e) {
      const code = e instanceof HttpError ? e.code : "";
      if (code === "already_verified") {
        verified({ ...user, email_verified: true });
        setNote("Почта уже подтверждена.");
      } else if (code === "too_many_emails") {
        setError(
          "Письмо уже отправлено недавно. Не больше одного в минуту и пяти в час.",
        );
        setLeft(WAIT);
      } else setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  if (user.email_verified)
    return (
      <section className="state">
        <span className="state__icon">
          <MailIcon size={32} />
        </span>
        <h2>Почта подтверждена</h2>
        <p>Можно размещать объявления.</p>
        <button type="button" onClick={() => navigate("/new")}>
          + Разместить объявление
        </button>
      </section>
    );
  return (
    <section className="state verify">
      <span className="state__icon">
        <MailIcon size={32} />
      </span>
      <h2>Проверьте почту</h2>
      <p>
        Мы отправили письмо на <b>{user.email}</b>. Откройте ссылку из письма —
        она действует 24 часа. Письма нет? Загляните в «Спам».
      </p>
      {!required && (
        <p className="verify__hint">
          Пока почта не подтверждена, объявления размещать можно.
        </p>
      )}
      <div className="verify__actions">
        <button
          type="button"
          className="button--secondary"
          onClick={resend}
          disabled={busy || left > 0}
        >
          {busy
            ? "Отправляем…"
            : left > 0
              ? `Отправить ещё раз через ${left} с`
              : "Отправить ещё раз"}
        </button>
        <a className="link" {...linkTo("/")}>
          К объявлениям
        </a>
      </div>
      <p role="status" className="verify__note">
        {note}
      </p>
      {error && (
        <p role="alert" className="field-error">
          {error}
        </p>
      )}
    </section>
  );
}

// /verify-email?token=…: the link from the email. Confirms, signs in and says so.
export function VerifyEmailPage({
  user,
  verified,
}: {
  user: User | null;
  verified: (user: User) => void;
}) {
  const [state, setState] = useState<
    { status: "loading" } | { status: "done" } | { status: "error"; code: string; message: string }
  >({ status: "loading" });
  const started = useRef(false);
  useEffect(() => {
    if (started.current) return;
    started.current = true;
    const token = new URLSearchParams(location.search).get("token") ?? "";
    // The token leaves the address bar at once: it should not stay in history or be shared.
    history.replaceState(null, "", "/verify-email");
    if (!token) {
      setState({ status: "error", code: "token_invalid", message: "" });
      return;
    }
    api
      .verifyEmail(token)
      .then(({ access_token, user }) => {
        session.set({ token: access_token, user });
        verified(user);
        setState({ status: "done" });
      })
      .catch((e) =>
        setState({
          status: "error",
          code: e instanceof HttpError ? e.code : "",
          message: (e as Error).message,
        }),
      );
  }, [verified]);

  if (state.status === "loading")
    return (
      <p className="loading-note" role="status">
        Подтверждаем почту…
      </p>
    );
  if (state.status === "done")
    return (
      <section className="state">
        <span className="state__icon">
          <MailIcon size={32} />
        </span>
        <h2>Почта подтверждена</h2>
        <p>Вы вошли в аккаунт и можете размещать объявления.</p>
        <div className="verify__actions">
          <button type="button" onClick={() => navigate("/new")}>
            + Разместить объявление
          </button>
          <a className="link" {...linkTo("/")}>
            К объявлениям
          </a>
        </div>
      </section>
    );
  const [title, text] = LINK_ERRORS[state.code] ?? [
    "Не удалось подтвердить почту",
    state.message,
  ];
  return (
    <section className="state" role="alert">
      <span className="state__icon state__icon--error">
        <AlertIcon size={32} />
      </span>
      <h2>{title}</h2>
      <p>{text}</p>
      <div className="verify__actions">
        {state.code === "token_used" || !user ? (
          <button type="button" onClick={() => navigate("/login")}>
            {user ? "К аккаунту" : "Войти"}
          </button>
        ) : (
          <button type="button" onClick={() => navigate("/check-email")}>
            Отправить новое письмо
          </button>
        )}
        <a className="link" {...linkTo("/")}>
          К объявлениям
        </a>
      </div>
    </section>
  );
}
