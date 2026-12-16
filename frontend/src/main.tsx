import { createRoot } from "react-dom/client";
import { useState, useEffect } from "react";
import { api } from "./api";
import { Form } from "./features/create-listing/Form";
import { FeedPage } from "./pages/FeedPage";
import "./style.css";
function App() {
  const [creating, toggle] = useState(false);
  const [categories, set] = useState<string[]>([]);
  const [error, fail] = useState("");
  useEffect(() => {
    api
      .categories()
      .then(set)
      .catch(() =>
        fail("Не удалось загрузить категории. Проверьте подключение к API."),
      );
  }, []);
  return (
    <main>
      <header className="site-header">
        <b>lalafo / Price Insight</b>
        <button className="button button--header" onClick={() => toggle(!creating)}>
          {creating ? "К ленте" : "+ Разместить"}
        </button>
      </header>
      <h1>{creating ? "Новое объявление" : "Объявления"}</h1>
      <p>Демоверсия · Оценки на тестовых данных</p>
      {error ||
        (!categories.length ? (
          "Загрузка…"
        ) : creating ? (
          <Form categories={categories} done={() => toggle(false)} />
        ) : (
          <FeedPage categories={categories} />
        ))}
    </main>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
