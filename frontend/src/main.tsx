import { createRoot } from "react-dom/client";
import { useState, useEffect } from "react";
import { api } from "./api";
import { Form } from "./features/create-listing/Form";
import { AuthForm } from "./features/auth/AuthForm";
import { FeedPage } from "./pages/FeedPage";
import { ListingPage } from "./pages/ListingPage";
import { session, SESSION_EXPIRED } from "./shared/session";
import { linkTo, match, navigate, usePath } from "./shared/router";
import { SearchIcon, TrendIcon, UserIcon } from "./shared/ui/icons";
import { dataNotes, type DataSource, type User } from "./entities";
import "./style.css";

const titles = {
  feed: "Объявления",
  create: "Новое объявление",
  login: "Вход",
};

function App() {
  const route = match(usePath());
  const [user, setUser] = useState<User | null>(
    () => session.get()?.user ?? null,
  );
  const [notice, setNotice] = useState("");
  // Where to go after a successful login.
  const [next, setNext] = useState("/");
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
      setNext("/");
      navigate("/login");
    };
    window.addEventListener(SESSION_EXPIRED, expired);
    return () => window.removeEventListener(SESSION_EXPIRED, expired);
  }, []);
  // /new opened directly without an account: ask to log in, then come back.
  useEffect(() => {
    if (route.name === "create" && !user) {
      setNotice("Войдите, чтобы разместить объявление");
      setNext("/new");
      navigate("/login", true);
    }
  }, [route.name, user]);
  useEffect(() => setMenu(false), [route.name]);
  const create = () => {
    if (user) return navigate("/new");
    setNotice("Войдите, чтобы разместить объявление");
    setNext("/new");
    navigate("/login");
  };
  const logout = () => {
    session.clear();
    setUser(null);
    setMenu(false);
    navigate("/");
  };
  const login = () => {
    setNotice("");
    setNext(location.pathname === "/login" ? "/" : location.pathname);
    navigate("/login");
  };
  return (
    <>
      <header className="site-header">
        <div className="site-header__inner">
          <a
            className="logo"
            aria-label="Price Insight, к объявлениям"
            {...linkTo("/")}
          >
            <span className="logo__mark">
              <TrendIcon size={20} />
            </span>
            Price Insight
          </a>
          <nav className="site-nav" aria-label="Разделы">
            <a
              className="site-nav__link"
              aria-current={route.name === "feed" ? "page" : undefined}
              {...linkTo("/")}
            >
              Объявления
            </a>
          </nav>
          <div className="site-header__actions">
            {route.name !== "create" && (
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
        {route.name in titles && (
          <div className="page-head">
            <h1>{titles[route.name as keyof typeof titles]}</h1>
            {route.name === "feed" && (
              <p>Сравнивайте предложения по рыночной оценке.</p>
            )}
          </div>
        )}
        {route.name === "listing" ? (
          <ListingPage id={route.id} />
        ) : route.name === "missing" ? (
          <section className="state">
            <span className="state__icon">
              <SearchIcon size={32} />
            </span>
            <h2>Страница не найдена</h2>
            <p>Проверьте адрес или вернитесь к объявлениям.</p>
            <button type="button" onClick={() => navigate("/")}>
              К ленте
            </button>
          </section>
        ) : route.name === "login" ? (
          <AuthForm
            notice={notice}
            done={(u) => {
              setUser(u);
              setNotice("");
              navigate(next, true);
            }}
          />
        ) : error ? (
          <p role="alert">{error}</p>
        ) : !categories.length ? (
          <p className="loading-note" role="status">
            Загрузка…
          </p>
        ) : route.name === "create" && user ? (
          <Form categories={categories} done={() => navigate("/")} />
        ) : route.name === "feed" ? (
          <FeedPage categories={categories} userId={user?.id} create={create} />
        ) : null}
        <p className="data-note">Демоверсия · {dataNotes[dataSource]}</p>
      </main>
      {route.name === "feed" && (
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
