import { createRoot } from "react-dom/client";
import { useState, useEffect, useRef } from "react";
import { api } from "./api";
import { Form } from "./features/create-listing/Form";
import { AuthForm } from "./features/auth/AuthForm";
import { CheckEmail, VerifyEmailPage } from "./features/auth/EmailVerification";
import { FeedPage } from "./pages/FeedPage";
import { ListingPage } from "./pages/ListingPage";
import { SellerPage } from "./pages/SellerPage";
import { ProfilePage } from "./pages/ProfilePage";
import { FavoritesPage } from "./pages/FavoritesPage";
import { session, SESSION_EXPIRED } from "./shared/session";
import { linkTo, match, navigate, usePath } from "./shared/router";
import {
  HeartIcon,
  MailIcon,
  SearchIcon,
  TrendIcon,
  UserIcon,
} from "./shared/ui/icons";
import { Avatar } from "./shared/ui/Avatar";
import {
  dataNotes,
  NO_FEATURES,
  type DataSource,
  type Features,
  type User,
} from "./entities";
import "./style.css";

const titles = {
  feed: "Объявления",
  create: "Новое объявление",
  profile: "Мой профиль",
  favorites: "Избранное",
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
  // Off until /api/health says otherwise: nothing about email shows while emails are not sent.
  const [features, setFeatures] = useState<Features>(NO_FEATURES);
  const [menu, setMenu] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);
  const menuButton = useRef<HTMLButtonElement>(null);
  // The profile menu closes on Esc (focus goes back to its button) and on a click elsewhere.
  useEffect(() => {
    if (!menu) return;
    const key = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      setMenu(false);
      menuButton.current?.focus();
    };
    const click = (e: MouseEvent) => {
      if (!menuRef.current?.contains(e.target as Node)) setMenu(false);
    };
    document.addEventListener("keydown", key);
    document.addEventListener("mousedown", click);
    return () => {
      document.removeEventListener("keydown", key);
      document.removeEventListener("mousedown", click);
    };
  }, [menu]);
  useEffect(() => {
    api
      .health()
      .then((h) => {
        setDataSource(h.data_source);
        if (h.features) setFeatures(h.features);
      })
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
  // /new or /profile/edit opened without an account: ask to log in, then come back.
  useEffect(() => {
    if (
      (route.name === "create" ||
        route.name === "profile" ||
        route.name === "check-email") &&
      !user
    ) {
      setNotice(
        route.name === "create"
          ? "Войдите, чтобы разместить объявление"
          : route.name === "profile"
            ? "Войдите, чтобы изменить профиль"
            : "Войдите, чтобы подтвердить почту",
      );
      setNext(location.pathname);
      navigate("/login", true);
    }
  }, [route.name, user]);
  useEffect(() => setMenu(false), [route.name]);
  // The saved session is a snapshot from login: the name, avatar or the email confirmation may
  // have changed since (old accounts are asked to confirm later). Refresh once per account load.
  const refreshed = useRef("");
  useEffect(() => {
    if (!user || refreshed.current === user.id) return;
    refreshed.current = user.id;
    api
      .me()
      .then((me) =>
        remember({
          ...user,
          display_name: me.display_name,
          avatar_url: me.avatar_url,
          email_verified: me.email_verified,
        }),
      )
      .catch(() => undefined);
  }, [user]);
  // Keep the header and the stored session in step after login or a profile edit.
  const remember = (next: User) => {
    const saved = session.get();
    if (saved) session.set({ ...saved, user: next });
    setUser(next);
  };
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
          {route.name === "login" ? (
            // Login and registration (Figma KAN-56): only the way back, no nav or CTA.
            <a className="site-header__back" {...linkTo("/")}>
              ← <span className="only-desktop">К объявлениям</span>
              <span className="only-mobile">Назад</span>
            </a>
          ) : (
            <>
              <nav className="site-nav" aria-label="Разделы">
                <a
                  className="site-nav__link"
                  aria-current={route.name === "feed" ? "page" : undefined}
                  {...linkTo("/")}
                >
                  Объявления
                </a>
                <a
                  className="site-nav__link"
                  aria-current={route.name === "favorites" ? "page" : undefined}
                  {...linkTo("/favorites")}
                >
                  Избранное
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
                <a
                  className="favorite site-header__fav"
                  aria-label="Избранное"
                  title="Избранное"
                  {...linkTo("/favorites")}
                >
                  <HeartIcon size={20} />
                </a>
                <div className="profile" ref={menuRef}>
                  {user && (
                    <a
                      className="profile__link"
                      title="Моя страница продавца"
                      {...linkTo(`/sellers/${user.id}`)}
                    >
                      {user.display_name ?? "Моя страница"}
                    </a>
                  )}
                  <button
                    ref={menuButton}
                    type="button"
                    className="profile__button"
                    aria-label={
                      user
                        ? `Профиль: ${user.display_name ?? "мой профиль"}`
                        : "Войти"
                    }
                    aria-expanded={user ? menu : undefined}
                    onClick={() => (user ? setMenu(!menu) : login())}
                  >
                    {user ? (
                      <Avatar url={user.avatar_url} size={22} />
                    ) : (
                      <UserIcon size={22} />
                    )}
                  </button>
                  {user && menu && (
                    <div className="profile__menu">
                      {/* The public name, not the email: the header is seen over the shoulder too. */}
                      <span className="profile__name">
                        {user.display_name ?? "Моя страница"}
                      </span>
                      <a className="link" {...linkTo(`/sellers/${user.id}`)}>
                        Мои объявления
                      </a>
                      <a className="link" {...linkTo("/profile/edit")}>
                        Мой профиль
                      </a>
                      <button type="button" className="link" onClick={logout}>
                        Выйти
                      </button>
                    </div>
                  )}
                </div>
              </div>
            </>
          )}
        </div>
      </header>
      {user &&
        user.email_verified === false &&
        features.email_verification &&
        route.name !== "check-email" &&
        route.name !== "verify-email" && (
          <div className="verify-banner" role="status">
            <MailIcon size={20} />
            <span>
              {features.email_verification_required
                ? "Подтвердите почту, чтобы размещать объявления."
                : "Подтвердите почту: ссылка в письме, которое мы отправили."}
            </span>
            <a className="link" {...linkTo("/check-email")}>
              Отправить письмо ещё раз
            </a>
          </div>
        )}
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
        ) : route.name === "seller" ? (
          <SellerPage id={route.id} userId={user?.id} />
        ) : route.name === "profile" ? (
          user ? (
            <ProfilePage
              saved={(me) =>
                remember({
                  ...user,
                  display_name: me.display_name,
                  avatar_url: me.avatar_url,
                })
              }
            />
          ) : null
        ) : route.name === "favorites" ? (
          <FavoritesPage />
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
        ) : route.name === "verify-email" ? (
          <VerifyEmailPage user={user} verified={remember} />
        ) : route.name === "check-email" ? (
          user ? (
            <CheckEmail
              user={user}
              required={features.email_verification_required}
              verified={remember}
            />
          ) : null
        ) : route.name === "login" ? (
          <AuthForm
            notice={notice}
            done={(u, registered) => {
              remember(u);
              setNotice("");
              // Right after signing up: say where the confirmation link went.
              if (registered && features.email_verification && !u.email_verified)
                return navigate("/check-email", true);
              navigate(next, true);
            }}
          />
        ) : error ? (
          <p role="alert">{error}</p>
        ) : !categories.length ? (
          <p className="loading-note" role="status">
            Загрузка…
          </p>
        ) : route.name === "create" &&
          user &&
          user.email_verified === false &&
          features.email_verification_required ? (
          <CheckEmail user={user} required verified={remember} />
        ) : route.name === "create" && user ? (
          <Form categories={categories} done={() => navigate("/")} />
        ) : route.name === "feed" ? (
          <FeedPage
            categories={categories}
            userId={user?.id}
            create={create}
            photoSearch={features.photo_search}
          />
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
