# CLAUDE.md — Lalafo Price Insight

Контекст для Claude Code. Прочитай целиком перед любой задачей. Если код расходится с этим файлом, сверься с `docs/api.md` и `docs/architecture.md`, затем обнови устаревший текст.

## 1. Что это и зачем

Hack Bishkek, Track 3: Lalafo Challenge. Это **прототип фичи для готового маркетплейса Lalafo**, а не отдельный сайт. Прототип упрощённо повторяет интерфейс Lalafo, чтобы показать фичу на питче.

**Проблема.** Продавец при подаче объявления не знает рыночную цену и ставит её наугад: товар не продаётся или уходит дёшево. Покупатель не может быстро понять, выгодна ли цена.

**Фича:**
- **Продавец.** Пока он заполняет форму, сервис показывает среднюю рыночную цену и диапазон (`POST /api/estimate`). Цена продавца в оценке не участвует.
- **Покупатель.** Каждое объявление в ленте получает метку: `below_market` (ниже рынка), `fair` (в рынке) или `overpriced` (выше рынка). Ленту можно отфильтровать по метке, состоянию и цене и отсортировать (`GET /api/listings?label=...&condition=...&price_min=...&sort=cheap`). Без данных (меньше 3 похожих) метки и цены нет: `null`, бейдж «Нет данных».
- **Данные.** Оценка строится по реальным объявлениям Lalafo (`ml/data/listings.csv`, 786 строк, 9 категорий). Менторы трека письменно разрешили собирать их скриптом `ml/collect_lalafo.py` и публиковать очищенными: без фото, имён и телефонов. Правила сбора — в `docs/data-collection.md`.
- **Демо.** Можно добавлять и удалять объявления и сразу видеть, как меняются оценка и метка.

**Сроки.** Сдача в чт 17.12 в 15:00: доказательства проблемы от 5+ реальных людей, публичный репозиторий с коммитами команды, живая ссылка на демо. Защита 18.12. Jira: проект KAN на lalafo-price-insight.atlassian.net.

**Данные.** Основные — реальные объявления Lalafo (`source=lalafo`, `data_source: real`). `ml/data/demo.csv` (1 320 синтетических строк, генерирует `ml/generate_demo.py`) только подменяет модели смартфонов, ноутбуков и наушников, которых нет в реальной выборке. Синтетику не выдавай за рыночные данные ни в коде, ни в интерфейсе, ни в документации: такие оценки помечены `data_source: demo`.

## 2. Стек (зафиксирован, менять только по согласованию с лидом)

| Часть | Технологии |
| --- | --- |
| Бэкенд | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0, psycopg 3 |
| БД | PostgreSQL 16 (Docker Compose). Без `DATABASE_URL` хранилище в памяти процесса |
| ML | pandas, scikit-learn, LightGBM, joblib |
| Фронтенд | React 19, TypeScript, Vite 7, обычный CSS (`src/style.css`) |
| Тесты | pytest, httpx и TestClient. Фронтенд проверяется сборкой `npm run build` |
| CI | GitHub Actions `.github/workflows/checks.yml`: pytest с PostgreSQL, обучение модели, сборка фронтенда |

Осознанно **не** используем Tailwind, React Router, MongoDB и отдельный ML-сервис. Не добавляй их без запроса. Маршруты (`/`, `/new`, `/login`, `/listings/<id>`, `/sellers/<id>`, `/profile/edit`) разбирает маленький роутер на History API в `frontend/src/shared/router.ts`; `frontend/vercel.json` отдаёт `index.html` на любой путь.

## 3. Архитектура (Clean Architecture)

Зависимости направлены только внутрь: `presentation → application → domain`, `infrastructure → application, domain`. Все части собираются только в `backend/app/main.py`.

```
backend/app/
├── domain/          Listing, Condition, PriceLabel, PriceEstimate, PriceLabeler (пороги 0.85 / 1.15)
│                    только стандартная библиотека Python
├── application/     use cases, DTO и порты (PriceEstimator, ListingRepository, CategoryRepository)
│   └── use_cases/   CreateListing, DeleteListing, ListListings, GetListing, EstimatePrice, GetCategories,
│                    UploadPhoto, GetSellerProfile, UpdateProfile, auth (Register/Login/GetCurrentUser)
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

1. Форма отправляет категорию, бренд, состояние, название и описание в `POST /api/estimate`. Запрос уходит через 500 мс после последнего изменения, предыдущий отменяется. В ответе `market_price`, `range_min`, `range_max`, `sample_size`, `confidence`, `quick_sale_price` (= `range_min`), `data_source` (`real`/`demo`) и `similar` (до 5 рыночных объявлений, ближайших по цене). Если в запросе есть необязательное `price` (цена из поля формы), ответ также содержит `label` от доменного `PriceLabeler`, и форма показывает «ниже рынка / в рынке / выше рынка» и разницу с оценкой. Без `price` поля `label` нет.
2. `POST /api/listings` требует `Authorization: Bearer <JWT>`, владелец берётся из токена: Pydantic проверяет вход → `CreateListing` создаёт `Listing` → `EstimatePrice` оценивает и считает метку → объявление сохраняется только после успешной оценки.
3. `GET /api/listings`: из хранилища выбирается страница, метки считаются заново. Поэтому смена модели меняет метки уже опубликованных объявлений. С фильтром `label` отбор идёт **до** пагинации: `ListListings` читает хранилище пачками по 100.
4. Метка: `price / market_price` < 0.85 → `below_market`, > 1.15 → `overpriced`, иначе `fair`. Границы входят в `fair`.
5. Ошибки: неизвестная категория и невалидный ввод дают 422, отсутствие данных для оценки 503, удаление несуществующего или чужого объявления 404, нет или неверный токен 401, занятый email 409, слишком много попыток входа 429.
6. Авторизация: `RegisterUser`, `LoginUser`, `GetCurrentUser` в `application/use_cases/auth.py`. Порты `UserRepository`, `PasswordHasher` (scrypt), `TokenService` (PyJWT HS256, 24 ч, секрет ≥ 32 байт), `LoginAttempts` (5 неудач за 15 минут, в памяти). Реализации лежат в `infrastructure/auth` и `infrastructure/db/users.py`.
6a. Подтверждение почты (`application/use_cases/verify_email.py`): регистрация шлёт ссылку `APP_URL/verify-email?token=…` через порт `EmailSender` (`BrevoEmailSender` или `ConsoleEmailSender`). В БД только SHA-256 токена (`email_verifications`), 24 ч, одноразовый. `POST /auth/verify-email` подтверждает и выдаёт токен входа, `POST /auth/resend-verification` — не чаще раза в минуту и 5 в час. Вход без подтверждения разрешён. Миграция 0006 пометила всех прежних пользователей подтверждёнными. Почту в логах пишем только маской `mask_email` (i***@gmail.com). `/api/health` отдаёт `features`, чтобы UI не показывал выключенное.
6b. Векторы фото (`application/use_cases/photo_vectors.py`): при включённом поиске `UploadPhoto` сразу считает вектор через порт `ImageEmbedder` (`infrastructure/vision/onnx_embedder.py`, MobileNetV2, 1280 float16 в `photos.embedding`). Ошибка модели не ломает загрузку. Старые фото индексирует `python -m app.backfill_photo_vectors` (start.sh запускает его в фоне при включённом флаге). numpy, Pillow и onnxruntime разрешены только слою infrastructure.
6c. Старые аккаунты (`application/use_cases/reverify.py`, `backend/scripts/request_verification.py`): `users.email_verified_via` (`email` / `migration` / NULL, миграция 0008). Скрипт снимает подтверждение «migration» и шлёт ссылку; демо-продавец, `VERIFY_EXCLUDE`, тестовые домены и домены без MX (порт `MailDomains`, DNS-over-HTTPS) пропускаются; ошибка провайдера возвращает статус и останавливает. Запускается вручную с машины владельца, порядок в `docs/email.md`.
7. Рыночные данные: одна таблица `listings` с полем `source`: `user` (обязателен `owner_id`), `lalafo` (уникальный `source_url`), `synthetic`. `python -m app.seed_market` идемпотентно грузит `demo.csv` и `listings.csv`. `main.market_rows` берёт `lalafo`, если таких строк ≥ 50, иначе `synthetic`. Объявления пользователей в оценку и `similar` не попадают. Без `DATABASE_URL` строки берутся из CSV `DATASET`.

### Оценщики (`ESTIMATOR`)

| Значение | Как считает |
| --- | --- |
| `baseline` (по умолчанию и в Compose) | Строится из `market_rows()` (БД или CSV). Медиана и квартили по группе «категория, состояние, бренд, модель, память»; в категориях без моделей (шины, велосипеды, коляски) — «категория, состояние, бренд», всегда `confidence: low`. Модель ищется в названии, затем в описании (алиасы «айфон», «PS5», «Apple Watch 9»). Меньше 3 объявлений в группе — 503 «нет данных»; 3–4 — `low`; от 5 — обычная оценка. Средние по бренду или категории за цену модели не выдаются |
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
| POST | /auth/register, /auth/login | 201 / 200, `access_token` и `user` |
| GET | /auth/me | текущий пользователь по токену |
| POST | /estimate | оценка без сохранения; с `price` добавляется `label` |
| POST | /listings | только с токеном; 201, объявление с `market_price` и `label` |
| GET | /listings | `q`, `category`, `label`, `limit` (1–100, по умолчанию 30), `offset` |
| DELETE | /listings/{id} | только владелец; 204 или 404 |

Любое изменение контракта требует правки `docs/api.md`, `presentation/schemas.py`, `frontend/src/entities` и тестов, а также сообщения лиду.

## 6. Команды

```sh
docker compose up --build                  # всё сразу: UI на :5173, Swagger на :8000/docs

# без Docker (Python 3.12, из корня)
python -m pip install -r backend/requirements-dev.txt -r ml/requirements.txt
python ml/generate_demo.py                 # пересобрать demo.csv из catalog.csv
python ml/train.py                         # создаёт ml/artifacts/model.joblib (учитывает DATASET)
cd backend && python -m pytest -q
cd backend && alembic upgrade head          # схема PostgreSQL, нужен DATABASE_URL
cd backend && python -m app.seed_market      # рыночные данные в БД, идемпотентно
cd backend && python scripts/seed_demo_listings.py --api-url http://localhost:8000 [--dry-run | --delete-demo]  # демо-лента, см. ниже
cd backend && python -m uvicorn app.main:app --reload
python ml/analyze_survey.py ml/data/raw/survey.csv   # сводка опроса → docs/evidence/survey-summary.md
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
| бэкенд | `JWT_SECRET` | Обязателен вне разработки, от 32 байт. В разработке генерируется случайный при старте |
| бэкенд | `APP_ENV` | `development` по умолчанию; на Render `production` |
| бэкенд | `EMAIL_PROVIDER`, `BREVO_API_KEY`, `EMAIL_FROM`, `EMAIL_FROM_NAME`, `APP_URL` | Письма подтверждения через Brevo (HTTP API, `docs/email.md`). Пустой `EMAIL_PROVIDER` — ссылка печатается в лог с маской адреса |
| бэкенд | `PHOTO_SEARCH_ENABLED`, `PHOTO_MODEL` | Поиск по фото (`docs/photo-search.md`). По умолчанию `false`: модель не загружается. Модель готовит стадия `model` в Dockerfile; без неё флаг ничего не включает |
| бэкенд | `EMAIL_VERIFICATION_REQUIRED` | `true` — публикация только с подтверждённой почтой (403 `email_not_verified`). По умолчанию `false` |
| фронтенд | `VITE_API_URL` | Адрес бэкенда без слэша. Пусто означает относительный `/api`. Вшивается при сборке |

`GET /api/health` возвращает `{"status":"ok","data_source":"demo"}` и служит health check для хостинга. По `data_source` фронтенд выбирает пометку в шапке.

## 7. Данные и обучение

- **Демо-объявления** (`backend/scripts/seed_demo_listings.py`): 45 объявлений, по 5 на категорию, от аккаунта «Демо продавец» (Бишкек) через публичный API. Учётные данные только из окружения: `DEMO_SELLER_EMAIL` + `DEMO_SELLER_PASSWORD` или `DEMO_SELLER_TOKEN`. Повторный запуск пропускает заголовки, которые уже есть у демо-продавца. `--dry-run` только печатает план, `--delete-demo` удаляет объявления демо-продавца; скрипт отказывается работать с аккаунтом под другим именем. Фото рисует сам скрипт (Pillow, только в `requirements-dev.txt`), чужие фото, в том числе с Lalafo, не используем. Это `source=user`, в оценку и обучение они не попадают. Засев прода — только с «да» лида: `--api-url https://lalafo-price-insight-api.onrender.com`.

- Колонки CSV: `category, brand, model, storage_gb, condition, title, description, price`. `condition` принимает значения `new | like_new | used | broken`, цена целая, больше нуля, в сомах.
- Категории в CSV должны совпадать с `StaticCategories` в `infrastructure/db/seed.py` и `CATEGORIES` в `ml/validate_dataset.py`: Смартфоны, Ноутбуки, Наушники, Планшеты, Смарт-часы, Игровые приставки, Шины, Велосипеды, Детские коляски. Новую категорию добавляй во все места, модели — в `ml/data/catalog.csv`.
- В git попадают `ml/data/demo.csv`, `ml/data/catalog.csv`, `ml/data/listings.csv` (очищенные реальные данные) и `ml/data/real_sample.template.csv`. Сырые выгрузки в `ml/data/raw/` не коммить.
- Реальные объявления попадают в оценку через сид: `ml/data/listings.csv` → `source=lalafo`. Переключение на них автоматическое, от 50 строк. `DATASET=listings.csv` нужен только для режима без БД и для `train.py`/lgbm.
- **Сбор Lalafo только по правилам из письменного разрешения менторов** (`docs/data-collection.md`): без фото, имён, телефонов и описаний; один поток, пауза не меньше 1,5 с, остановка на 403/429/503/капче, защиту не обходить. Само сообщение с разрешением не публиковать и в `docs/evidence/` не класть.
- Схема PostgreSQL меняется только новой миграцией в `backend/migrations/versions`. `create_all` работает только для SQLite в тестах. `tests/test_unified_db.py` сверяет миграции с моделями.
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
- Права проверяются в сценариях (`DeleteListing` сверяет владельца), а не в роутерах. Владельца берём только из токена, `owner_id` в теле запроса отклоняется (422).
- Тексты интерфейса и ошибок API пиши на русском, идентификаторы в коде на английском.
- Не меняй стек, структуру слоёв и контракт API молча. Если считаешь, что это нужно, объясни почему и дождись подтверждения.

## 9. Известные пробелы (по приоритету для демо)

1. Мало реальных данных по планшетам, часам и приставкам: в большинстве групп меньше 3 объявлений, сервис отвечает «нет данных». Шины, велосипеды и коляски оцениваются только по бренду, без размера и модели — грубо (метрики в README).
2. Опрос пилотный: n = 14 (`docs/evidence/survey-summary.md`, `ml/analyze_survey.py --until`). Около 100 поздних шаблонных ответов в выводах не используются.
3. Токен в `localStorage` (упрощение для хакатона), ограничение попыток входа в памяти одного процесса.
4. LightGBM всегда возвращает `confidence="low"`, а диапазон берёт из IQR группы. Квантильная регрессия (alpha 0.25 / 0.5 / 0.75) даст честный диапазон.
5. Нет города в объявлении; «Позвонить» и «Написать» — заглушки с подписью «Прототип».
6. Метки и оценка считаются при каждом чтении, а фильтр по метке читает всё хранилище. Для большой ленты нужна пакетная оценка.
7. Бесплатная база Render живёт около 30 дней, резервных копий нет.
