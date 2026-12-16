# CLAUDE.md — Lalafo Price Insight

Контекст для Claude Code. Прочитай целиком перед любой задачей. Если код расходится с этим файлом, сверься с `docs/api.md` и `docs/architecture.md`, затем обнови устаревший текст.

## 1. Что это и зачем

Hack Bishkek, Track 3: Lalafo Challenge. Это **прототип фичи для готового маркетплейса Lalafo**, а не отдельный сайт. Прототип упрощённо повторяет интерфейс Lalafo, чтобы показать фичу на питче.

**Проблема.** Продавец при подаче объявления не знает рыночную цену и ставит её наугад: товар не продаётся или уходит дёшево. Покупатель не может быстро понять, выгодна ли цена.

**Фича:**
- **Продавец.** Пока он заполняет форму, сервис показывает среднюю рыночную цену и диапазон (`POST /api/estimate`). Цена продавца в оценке не участвует.
- **Покупатель.** Каждое объявление в ленте получает метку: `below_market` (ниже рынка), `fair` (в рынке) или `overpriced` (выше рынка). Ленту можно отфильтровать по метке (`GET /api/listings?label=...`).
- **Данные.** Модель обучается на таблице объявлений. Реальные объявления собираются вручную. **Lalafo автоматически не парсим.**
- **Демо.** Можно добавлять и удалять объявления и сразу видеть, как меняются оценка и метка.

**Сроки.** Сдача в чт 17.12 в 15:00: доказательства проблемы от 5+ реальных людей, публичный репозиторий с коммитами команды, живая ссылка на демо. Защита 18.12. Jira: проект KAN на lalafo-price-insight.atlassian.net.

**Текущие данные синтетические:** в `ml/data/demo.csv` 1 320 строк, их генерирует `ml/generate_demo.py` из каталога `ml/data/catalog.csv` (51 модель, 66 конфигураций). Не выдавай эти цены за рыночные ни в коде, ни в интерфейсе, ни в документации. Пометка «демо на тестовых данных» в интерфейсе остаётся, пока нет реальной выборки.

## 2. Стек (зафиксирован, менять только по согласованию с лидом)

| Часть | Технологии |
| --- | --- |
| Бэкенд | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0, psycopg 3 |
| БД | PostgreSQL 16 (Docker Compose). Без `DATABASE_URL` хранилище в памяти процесса |
| ML | pandas, scikit-learn, LightGBM, joblib |
| Фронтенд | React 19, TypeScript, Vite 7, обычный CSS (`src/style.css`) |
| Тесты | pytest, httpx и TestClient. Фронтенд проверяется сборкой `npm run build` |
| CI | GitHub Actions `.github/workflows/checks.yml`: pytest с PostgreSQL, обучение модели, сборка фронтенда |

Осознанно **не** используем Tailwind, React Router, MongoDB и отдельный ML-сервис. Не добавляй их без запроса. Двух экранов (лента и форма), которые переключаются в `main.tsx`, для прототипа достаточно.

## 3. Архитектура (Clean Architecture)

Зависимости направлены только внутрь: `presentation → application → domain`, `infrastructure → application, domain`. Все части собираются только в `backend/app/main.py`.

```
backend/app/
├── domain/          Listing, Condition, PriceLabel, PriceEstimate, PriceLabeler (пороги 0.85 / 1.15)
│                    только стандартная библиотека Python
├── application/     use cases, DTO и порты (PriceEstimator, ListingRepository, CategoryRepository)
│   └── use_cases/   CreateListing, DeleteListing, ListListings, EstimatePrice, GetCategories
├── infrastructure/
│   ├── db/          SQLAlchemy-репозиторий, in-memory репозиторий, StaticCategories (seed.py)
│   └── ml/          StubEstimator, BaselineEstimator, LgbmEstimator
├── presentation/    роутеры FastAPI, схемы Pydantic, получение use cases (dependencies.py)
├── config.py        Settings из переменных окружения
└── main.py          composition root, обработчики ошибок, жизненный цикл
ml/                  catalog.csv, demo.csv, generate_demo.py, train.py; model.joblib в git не попадает
frontend/src/        api/ (единственное место с fetch), entities/, features/, pages/, shared/ui/
docs/                api.md (контракт), architecture.md
```

`backend/tests/test_architecture.py` проверяет следующие правила. Тест не ослабляй.
- `domain` импортирует только стандартную библиотеку и сам себя.
- `application` знает только `domain` и себя.
- `presentation` импортирует только `application`, FastAPI и Pydantic, без `infrastructure` и `domain` напрямую.
- `infrastructure` импортирует `application`, `domain`, SQLAlchemy, joblib и pandas.

Без автоматической проверки, но обязательно:
- Бизнес-правила (метки, проверка категории) живут в `domain` и `application`, а не в роутерах и не в React. Пороги меток на фронтенде не дублируются.
- Новая модель подключается **только** как адаптер порта `PriceEstimator` в `infrastructure/ml` и одна ветка в `build_estimator` в `main.py`.
- Компоненты React вызывают API только через `src/api`, без прямого `fetch`.

## 4. Как работает система

1. Форма отправляет категорию, бренд, состояние, название и описание в `POST /api/estimate`. Запрос уходит через 500 мс после последнего изменения, предыдущий отменяется. В ответе `market_price`, `range_min`, `range_max`, `sample_size`, `confidence`. Если в запросе есть необязательное `price` (цена из поля формы), ответ также содержит `label` от доменного `PriceLabeler`, и форма показывает «ниже рынка / в рынке / выше рынка» и разницу с оценкой. Без `price` поля `label` нет.
2. `POST /api/listings`: Pydantic проверяет вход → `CreateListing` создаёт `Listing` → `EstimatePrice` оценивает и считает метку → объявление сохраняется только после успешной оценки.
3. `GET /api/listings`: из хранилища выбирается страница, метки считаются заново. Поэтому смена модели меняет метки уже опубликованных объявлений. С фильтром `label` отбор идёт **до** пагинации: `ListListings` читает хранилище пачками по 100.
4. Метка: `price / market_price` < 0.85 → `below_market`, > 1.15 → `overpriced`, иначе `fair`. Границы входят в `fair`.
5. Ошибки: неизвестная категория и невалидный ввод дают 422, отсутствие данных для оценки 503, удаление несуществующего UUID 404.

### Оценщики (`ESTIMATOR`)

| Значение | Как считает |
| --- | --- |
| `baseline` (по умолчанию и в Compose) | Медиана и квартили по группе. Модель ищется в названии, затем в описании (алиасы «айфон», «про», «макс»), объём памяти берётся из текста. Если объёма нет в каталоге, берётся первая конфигурация модели. Откат: категория+состояние+бренд+модель+память → категория+состояние+бренд → категория+состояние → 503 |
| `lgbm` | Нужен `ml/artifacts/model.joblib` (`python ml/train.py`). Цена берётся из LightGBM, диапазон из половины IQR группы baseline, `confidence` всегда `low`. Для неизвестной модели возвращается результат baseline |
| `stub` | Всегда 10 000 сом, только для проверки контракта |

`confidence` в baseline зависит от размера группы: до 10 примеров `low`, 10–49 `medium`, от 50 `high`. Это эвристика по объёму выборки, а не точность модели.

**Состояние товара учитывается всегда:** группа без состояния не используется.

`DATASET` задаёт имя CSV в `ml/data` (по умолчанию `demo.csv`). Его читают бэкенд (baseline и lgbm) и `ml/train.py`. При обучении и запуске значение должно совпадать.

## 5. HTTP API (кратко, полный контракт в `docs/api.md`)

База `/api`, формат JSON, цены целые в сомах, id объявлений в формате UUID.

| Метод | Путь | Результат |
| --- | --- | --- |
| GET | /categories | массив строк |
| POST | /estimate | оценка без сохранения; с `price` добавляется `label` |
| POST | /listings | 201, объявление с `market_price` и `label` |
| GET | /listings | `q`, `category`, `label`, `limit` (1–100, по умолчанию 30), `offset` |
| DELETE | /listings/{id} | 204 или 404 |

Любое изменение контракта требует правки `docs/api.md`, `presentation/schemas.py`, `frontend/src/entities` и тестов, а также сообщения лиду.

## 6. Команды

```sh
docker compose up --build                  # всё сразу: UI на :5173, Swagger на :8000/docs

# без Docker (Python 3.12, из корня)
python -m pip install -r backend/requirements-dev.txt -r ml/requirements.txt
python ml/generate_demo.py                 # пересобрать demo.csv из catalog.csv
python ml/train.py                         # создаёт ml/artifacts/model.joblib (учитывает DATASET)
cd backend && python -m pytest -q
cd backend && python -m uvicorn app.main:app --reload
cd frontend && npm ci && npm run dev
cd frontend && npm run build               # tsc + vite, обязательно перед коммитом
```

Тест PostgreSQL запускается только при заданном `TEST_DATABASE_URL`, тест LightGBM только при готовом артефакте.

### Переменные окружения

| Где | Переменная | Смысл |
| --- | --- | --- |
| бэкенд | `DATABASE_URL` | Пусто означает память. `postgres://` и `postgresql://` переводятся на `postgresql+psycopg://`, `sslmode` сохраняется |
| бэкенд | `ESTIMATOR`, `DATASET` | см. раздел 4 |
| бэкенд | `FRONTEND_URL` | Origins для CORS через запятую. Пусто означает, что CORS выключен (в разработке работает прокси Vite) |
| бэкенд | `PORT` | Порт uvicorn в Docker, по умолчанию 8000 |
| фронтенд | `VITE_API_URL` | Адрес бэкенда без слэша. Пусто означает относительный `/api`. Вшивается при сборке |

`GET /api/health` возвращает `{"status":"ok"}` и служит health check для хостинга.

## 7. Данные и обучение

- Колонки CSV: `category, brand, model, storage_gb, condition, title, description, price`. `condition` принимает значения `new | like_new | used | broken`, цена целая, больше нуля, в сомах.
- Категории в CSV должны совпадать с `StaticCategories` в `infrastructure/db/seed.py`: «Смартфоны», «Ноутбуки», «Наушники». Новую категорию добавляй в оба места.
- В git попадают `ml/data/demo.csv`, `ml/data/catalog.csv`, `ml/data/listings.csv` (очищенные реальные данные) и `ml/data/real_sample.template.csv`. Сырые выгрузки в `ml/data/raw/` не коммить.
- Для реальных данных положи `ml/data/listings.csv` и запускай и бэкенд, и `train.py` с `DATASET=listings.csv`.
- `model.joblib` загружается через joblib: используй только собственные артефакты и одинаковые версии библиотек.
- Не заявляй точность модели, пока она не измерена на отложенной выборке реальных данных. На синтетике модель не оценивай.

## 8. Ветки и правила работы

Модель веток описана в `CONTRIBUTING.md`:
- `main` — стабильная сборка, её деплоит Vercel. Напрямую не трогать.
- `develop` — интеграция и тесты.
- `feature/<название>`, `fix/<название>`, `docs/<название>` создаются от `develop` и возвращаются в `develop` через PR. В названии PR указывается ключ `KAN-N`.

Правила:
- Без явного «да» лида не делай: изменение `main`, удаление веток на GitHub, force-push, реальный деплой.
- Делай минимальные правки в рамках задачи, не переписывай соседний код и не добавляй зависимости без причины.
- Любая правка поведения идёт с тестом. Перед завершением запусти `pytest` и `npm run build`.
- Коммиты маленькие, с префиксами `feat:`, `fix:`, `docs:`, `chore:`.
- Не коммить секреты, `.env`, `*.joblib` и сырые данные. Пароль БД в Compose демонстрационный и только для локального запуска.
- Авторизации нет, любой клиент может удалять объявления. Учитывай это при публичном демо.
- Тексты интерфейса и ошибок API пиши на русском, идентификаторы в коде на английском.
- Не меняй стек, структуру слоёв и контракт API молча. Если считаешь, что это нужно, объясни почему и дождись подтверждения.

## 9. Известные пробелы (по приоритету для демо)

1. Живая подсказка по цене сделана: форма передаёт `price` в `/estimate` и показывает метку из ответа и разницу с оценкой. Осталось довести вид по макетам (ветка `feature/ui-polish`).
2. Деплой подготовлен, но не выполнен: инструкция в разделе «Деплой» README, переменные в `backend/.env.example` и `frontend/.env.example`.
3. Нет реальных данных и измеренной точности (ветка `feature/real-data-eval`).
4. LightGBM всегда возвращает `confidence="low"`, а диапазон берёт из IQR группы. Квантильная регрессия (alpha 0.25 / 0.5 / 0.75) даст честный диапазон.
5. Нет миграций: `create_all` создаёт только отсутствующие таблицы. Ветка `feature/database` с Alembic пока не подключена к `backend/app`.
6. Нет фото и города в объявлении и нет сортировки ленты. С Lalafo совпадают только цвета.
7. Метки и оценка считаются при каждом чтении, а фильтр по метке читает всё хранилище. Для большой ленты нужна пакетная оценка.
