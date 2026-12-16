import { createRoot } from "react-dom/client";
import { useState, useEffect } from "react";
import { api } from "./api";
import { Form } from "./features/create-listing/Form";
import { AuthForm } from "./features/auth/AuthForm";
import { FeedPage } from "./pages/FeedPage";
import { session, SESSION_EXPIRED } from "./shared/session";
import { dataNotes, type DataSource, type User } from "./entities";
import "./style.css";

type View = "feed" | "create" | "login";
const titles: Record<View, string> = {
  feed: "Объявления",
  create: "Новое объявление",
  login: "Вход",
};

function App() {
  const [view, show] = useState<View>("feed");
  const [user, setUser] = useState<User | null>(
    () => session.get()?.user ?? null,
  );
  const [notice, setNotice] = useState("");
  // Where to go after a successful login.
  const [next, setNext] = useState<View>("feed");
  const [categories, set] = useState<string[]>([]);
  const [error, fail] = useState("");
  const [dataSource, setDataSource] = useState<DataSource>("demo");
  useEffect(() => {
    api
      .health()
      .then((h) => setDataSource(h.data_source))
      .catch(() => undefined);
  }, []);
  useEffect(() => {
    api
      .categories()
      .then(set)
      .catch(() =>
        fail("Не удалось загрузить категории. Проверьте подключение к API."),
      );
  }, []);
  useEffect(() => {
    const expired = () => {
      setUser(null);
      setNotice("Сессия истекла. Войдите снова.");
      setNext("feed");
      show("login");
    };
    window.addEventListener(SESSION_EXPIRED, expired);
    return () => window.removeEventListener(SESSION_EXPIRED, expired);
  }, []);
  const create = () => {
    if (user) return show("create");
    setNotice("Войдите, чтобы разместить объявление");
    setNext("create");
    show("login");
  };
  return (
    <main>
      <header className="site-header">
        <b>lalafo / Price Insight</b>
        <nav>
          {view !== "feed" && (
            <button className="link" onClick={() => show("feed")}>
              К ленте
            </button>
          )}
          {user ? (
            <>
              <small>{user.email}</small>
              <button
                className="link"
                onClick={() => {
                  session.clear();
                  setUser(null);
                  show("feed");
                }}
              >
                Выйти
              </button>
            </>
          ) : (
            view !== "login" && (
              <button
                className="link"
                onClick={() => {
                  setNotice("");
                  setNext("feed");
                  show("login");
                }}
              >
                Войти
              </button>
            )
          )}
          {view !== "create" && (
            <button className="button button--header" onClick={create}>
              + Разместить
            </button>
          )}
        </nav>
      </header>
      <h1>{titles[view]}</h1>
      <p>Демоверсия · {dataNotes[dataSource]}</p>
      {view === "login" ? (
        <AuthForm
          notice={notice}
          done={(u) => {
            setUser(u);
            setNotice("");
            show(next);
          }}
        />
      ) : (
        error ||
        (!categories.length ? (
          "Загрузка…"
        ) : view === "create" && user ? (
          <Form categories={categories} done={() => show("feed")} />
        ) : (
          <FeedPage categories={categories} userId={user?.id} />
        ))
      )}
    </main>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
