import { createRoot } from "react-dom/client";
import { useState, useEffect } from "react";
import { api } from "./api";
import { Form } from "./features/create-listing/Form";
import { AuthForm } from "./features/auth/AuthForm";
import { FeedPage } from "./pages/FeedPage";
import { session, SESSION_EXPIRED } from "./shared/session";
import { TrendIcon, UserIcon } from "./shared/ui/icons";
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
  const [menu, setMenu] = useState(false);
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
  const logout = () => {
    session.clear();
    setUser(null);
    setMenu(false);
    show("feed");
  };
  const login = () => {
    setNotice("");
    setNext("feed");
    show("login");
  };
  return (
    <>
      <header className="site-header">
        <div className="site-header__inner">
          <button
            type="button"
            className="logo"
            onClick={() => show("feed")}
            aria-label="Price Insight, к объявлениям"
          >
            <span className="logo__mark">
              <TrendIcon size={20} />
            </span>
            Price Insight
          </button>
          <nav className="site-nav" aria-label="Разделы">
            <button
              type="button"
              className="site-nav__link"
              aria-current={view === "feed" ? "page" : undefined}
              onClick={() => show("feed")}
            >
              Объявления
            </button>
          </nav>
          <div className="site-header__actions">
            {view !== "create" && (
              <button
                type="button"
                className="site-header__cta"
                onClick={create}
              >
                + Разместить объявление
              </button>
            )}
            <div className="profile">
              <button
                type="button"
                className="profile__button"
                aria-label={user ? `Профиль: ${user.email}` : "Войти"}
                aria-expanded={user ? menu : undefined}
                onClick={() => (user ? setMenu(!menu) : login())}
              >
                <UserIcon size={22} />
              </button>
              {user && menu && (
                <div className="profile__menu">
                  <small>{user.email}</small>
                  <button type="button" className="link" onClick={logout}>
                    Выйти
                  </button>
                </div>
              )}
            </div>
          </div>
        </div>
      </header>
      <main>
        <div className="page-head">
          <h1>{titles[view]}</h1>
          {view === "feed" && (
            <p>Сравнивайте предложения по рыночной оценке.</p>
          )}
        </div>
        {view === "login" ? (
          <AuthForm
            notice={notice}
            done={(u) => {
              setUser(u);
              setNotice("");
              show(next);
            }}
          />
        ) : error ? (
          <p role="alert">{error}</p>
        ) : !categories.length ? (
          <p className="loading-note" role="status">
            Загрузка…
          </p>
        ) : view === "create" && user ? (
          <Form categories={categories} done={() => show("feed")} />
        ) : (
          <FeedPage categories={categories} userId={user?.id} create={create} />
        )}
        <p className="data-note">Демоверсия · {dataNotes[dataSource]}</p>
      </main>
      {view === "feed" && (
        <div className="mobile-cta">
          <button type="button" onClick={create}>
            + Разместить объявление
          </button>
        </div>
      )}
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
