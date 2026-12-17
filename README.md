# Lalafo Price Insight

**Живое демо:** https://lalafo-price-insight.vercel.app · **API:** https://lalafo-price-insight-api.onrender.com/docs · [Как развернуть](#деплой)

Бесплатный сервер засыпает без запросов: если первая загрузка не прошла, подождите минуту и нажмите «Повторить».

A prototype feature for the Lalafo marketplace, built at Hack Bishkek (Track 3: Lalafo Challenge).

## Problem
Sellers don't know the real market price when posting a listing, so they price at random: items sit unsold for months or go for too little. Buyers can't quickly tell whether a price is fair.

## Solution
- **For sellers:** while filling in a listing, the form shows the market price, a typical range, a quick-sale price and up to five similar listings, and tells whether the seller's price is below, within or above the market.
- **For buyers:** every item in the feed gets a price label (below market, fair, overpriced), and the feed can be filtered by it.
- **Data:** the estimator learns from 323 real Lalafo listings (smartphones; collected with the track mentors' permission, without photos, names or phones) and falls back to synthetic demo data for models the sample does not cover. Every answer says which data it used.
- **Listing page:** every card opens its own page (`/listings/<id>`, works on reload and as a shared link) with the price label, market range, quick-sale price, full description and similar listings.
- **Prototype:** Lalafo-style UI built from the team's Figma tokens, with registration and login; signed-in users publish listings with a photo and can delete only their own.

## Screens
Screenshots of the prototype on demo data (prices in the estimates are synthetic, as the UI says).

| Feed with price labels | Listing form with the market estimate | Phone, 390 px |
| --- | --- | --- |
| ![Feed: listings labelled below market, fair or above market](docs/screens/feed.png) | ![Create listing: market estimate for a used iPhone 13 128 GB and a price of 32 000 som marked above market](docs/screens/create-estimate.png) | ![The same form on a 390 px phone screen](docs/screens/mobile.png) |

## Team
5 people: ML and lead, backend and DB, frontend, designer, pitcher.

## Локальный запуск

Из корня проекта выполните `docker compose up --build`. Откройте [ленту](http://localhost:5173) или [Swagger UI](http://localhost:8000/docs). В Compose используются PostgreSQL и медианный оценщик. Для остановки выполните `docker compose down`. Данные сохраняются в томе `pgdata`.

Для проверки создайте объявление «Смартфоны → Apple → Б/у» с названием «iPhone 17 Pro Max 256 ГБ» за 70 000 сом. Оценка по реальным объявлениям составит 99 000 сом. Блок оценки обновится после паузы в 500 мс. После публикации в ленте появится метка «Ниже рынка».

**Оценка строится по 323 реальным объявлениям Lalafo** ([ml/data/listings.csv](ml/data/listings.csv), смартфоны Apple, Samsung, Xiaomi, Google, собраны 17.12.2026 с разрешения менторов трека, без фото, имён и телефонов продавцов). Для них интерфейс пишет «Оценки по реальным объявлениям Lalafo», а похожие объявления ведут на Lalafo. Модели, которых в выборке нет (ноутбуки, большинство наушников, редкие конфигурации), оцениваются по 1 320 синтетическим объявлениям с пометкой «Оценки на тестовых данных». В ленте рыночных объявлений нет: там только то, что опубликовали пользователи. **Все суммы указаны в сомах.** Публиковать объявления можно только после регистрации, удалять — только свои.

При старте контейнера `backend/start.sh` применяет миграции Alembic, загружает рыночные данные (`python -m app.seed_market`, повторный запуск ничего не дублирует) и запускает uvicorn.

### Без Docker

В активном виртуальном окружении Python 3.12 из корня проекта выполните

```sh
python -m pip install -r backend/requirements-dev.txt
cd backend
python -m pytest -q
python -m uvicorn app.main:app --reload
```

Во втором терминале из корня проекта с Node.js 24 выполните

```sh
cd frontend
npm ci
npm run dev
```

По умолчанию процесс хранит объявления в памяти и рассчитывает медиану по демоданным. Для сохранения данных между перезапусками задайте `DATABASE_URL` в формате `postgresql+psycopg://user:password@host/dbname`. Для фиксированной заглушки задайте `ESTIMATOR=stub` перед запуском сервера. В PowerShell используйте `$env:ESTIMATOR = "stub"`.

## Результат теста

Точность измерена только на реальных объявлениях Lalafo со ссылками на источник: 323 строки после очистки, 243 для обучения, 80 отложено. Сбор и очистка описаны в [docs/data-collection.md](docs/data-collection.md), полный отчёт — [docs/validation.md](docs/validation.md). На синтетических данных модель не оценивается.

| Оценщик | Оценено из отложенных | MAE, сом | MAPE | В пределах ±15% | Цена в диапазоне 25–75% |
| --- | ---: | ---: | ---: | ---: | ---: |
| baseline | 80 из 80 | 8 234 | 22,3% | 66,2% | 27,5% |
| lgbm | 80 из 80 | 8 637 | 24,6% | 61,3% | 37,5% |

Таблица — для разбиения с seed 42. Выборка маленькая, поэтому мы повторили проверку на 10 разных разбиениях: у baseline MAPE от 15,5% до 29,6% (в среднем 19,8%), в пределах ±15% от 51% до 69% оценок (в среднем 63%). LightGBM хуже по MAPE во всех 10 разбиениях.

**Вывод.** LightGBM не лучше baseline по MAE, MAPE и доле в ±15%, поэтому на проде работает baseline: медианы и квартили похожих объявлений. Около двух третей оценок отличаются от цены объявления не больше чем на 15%.

**Как проверяли, чтобы не обмануть себя.** Разбиение по группам: объявления с одинаковым заголовком (один продавец выставляет товар под разными ссылками) целиком попадают либо в обучение, либо в проверку, ссылки не пересекаются (`ml/evaluate.py`, тест `test_evaluate_keeps_repeated_posts_on_one_side`). Одна и та же модель в обеих частях — не утечка: оценить новое объявление известной модели и есть задача. Фильтр выбросов при очистке видит всю выборку, но убирает только 2 строки. Без него MAPE и доля в ±15% почти те же (19,2% и 65,0%), а MAE теряет смысл: в отложенную часть попадает объявление с ценой-заглушкой 999 999 999 сом.

**Слабые места.** Диапазон 25–75% узкий: реальная цена попадает в него в 27,5% случаев, а у честного диапазона должно быть около 50%. В группах мало объявлений: в среднем (медиана) 2 объявления на модель, память и состояние, 5 и больше — только в 23 группах из 111. Цена объявления — это запрос продавца, а не цена сделки.

Почему нет автоматического сбора с Lalafo: пользовательское соглашение (п. 2.22.2) запрещает копировать информацию сервиса без письменного разрешения. Подробности и план описаны в [docs/data-collection.md](docs/data-collection.md).

## Авторизация и данные

- `POST /api/auth/register` и `POST /api/auth/login` выдают JWT (HS256, 24 часа), фронтенд передаёт его в заголовке `Authorization: Bearer`. Пароли хранятся как scrypt-хэши с солью. После 5 неудачных входов за 15 минут вход по этому email блокируется (429).
- Лента и оценка доступны без входа. Для публикации нужен вход, владелец берётся из токена. Удалить чужое объявление нельзя (404), объявления из рыночных данных не удаляет никто.
- Одна таблица `listings` хранит объявления пользователей (`source=user`) и рыночные данные (`lalafo` — реальные со ссылкой, `synthetic` — демо). Оценщик учится только на рыночных данных: на `lalafo`, если таких строк ≥ 50, иначе на `synthetic`. Объявления пользователей в оценку не попадают.
- `GET /api/listings/{id}` открывает любое объявление без входа. Поле `is_owner` равно `true` только для автора с действующим токеном; кнопку «Удалить» фронтенд показывает только ему. Почта владельца в ответах не отдаётся.
- Фото: браузер сжимает снимок до 1280 px и не больше 1 МБ, бэкенд проверяет сигнатуру (JPEG, PNG, WebP), вырезает из JPEG метаданные EXIF (в том числе GPS) и хранит файл в таблице `photos`. До 50 фото на пользователя. Поэтому фото переживают перезапуск Render, где диск временный.
- Схема PostgreSQL создаётся только миграциями Alembic (`backend/migrations`), см. [docs/api.md](docs/api.md) и [docs/architecture.md](docs/architecture.md).

## Деплой

Схема: фронтенд на Vercel, бэкенд в Docker на Render, PostgreSQL на Render. Всё для Render описано в [render.yaml](render.yaml) (Blueprint). Production собирается из ветки `main`.

### 1. Бэкенд и база на Render

1. Dashboard → New → **Blueprint** → выберите этот репозиторий, ветка `main`.
2. Render создаст сервис `lalafo-price-insight-api` и базу `lalafo-price-insight-db` (PostgreSQL 16, Frankfurt, free). `DATABASE_URL` подставится из базы, `JWT_SECRET` сгенерируется.
3. `FRONTEND_URL` пока оставьте пустым → Apply.
4. Проверьте `https://<сервис>.onrender.com/api/health`: ответ `{"status":"ok","data_source":"real"}` (при старте `ml/data/listings.csv` загружается в базу; без него — `demo`).

При каждом старте контейнер применяет миграции, загружает рыночные данные и только потом принимает запросы.

Ограничения бесплатного плана Render: сервис засыпает после 15 минут без запросов и просыпается около минуты, поэтому перед показом откройте `/api/health`. Бесплатная база удаляется примерно через 30 дней (плюс 14 дней отсрочки), резервных копий нет.

### 2. Фронтенд на Vercel

1. Add New… → Project → импортируйте этот репозиторий.
2. Root Directory: `frontend`, Framework Preset: **Vite**, Build Command: `npm run build`, Output Directory: `dist`.
3. Переменная `VITE_API_URL`: адрес бэкенда без слэша в конце, например `https://lalafo-price-insight-api.onrender.com`.
4. Deploy. Затем вставьте адрес сайта в `FRONTEND_URL` на Render, например `https://lalafo-price-insight.vercel.app`, и сохраните: сервис перезапустится. Нужен именно тот адрес, который открывают в браузере (production-домен, не адрес отдельного деплоя). Несколько адресов пишутся через запятую. Если адрес не совпадает, браузер пишет «Failed to fetch», а в логах Render при старте видно строку `CORS allows ...` со списком разрешённых адресов.

Адреса страниц настоящие (`/listings/<id>`, `/new`, `/login`): [frontend/vercel.json](frontend/vercel.json) отдаёт `index.html` на любой путь, поэтому F5 и прямая ссылка не дают 404.

`VITE_API_URL` вшивается при сборке: после изменения нужен Deployments → … → Redeploy. Судьям даём короткий production-домен `*.vercel.app`. Проверьте Settings → Deployment Protection и откройте ссылку в приватном окне и с телефона.

Шаблоны переменных лежат в [backend/.env.example](backend/.env.example) и [frontend/.env.example](frontend/.env.example). Файлы `.env` в git не попадают. Вне разработки (`APP_ENV` не `development`) бэкенд не стартует без `JWT_SECRET` длиной от 32 байт.

## Ограничения прототипа

- Реальная выборка — 320 смартфонов и 3 пары наушников за один день сбора. Ни одно объявление ноутбука не прошло строгий отбор (модель из каталога, объём диска и состояние в заголовке), поэтому ноутбуки оцениваются на тестовых данных. Объявления наушников почти все копии AirPods за 500–2 500 сом; очистка отсекает цены ниже 30% от ориентира каталога.
- Цена для быстрой продажи — нижняя граница диапазона (25-й перцентиль похожих объявлений). Как быстро продаётся товар по такой цене, мы не измеряли.
- Токен хранится в `localStorage`. Это упрощение для хакатона: при XSS его можно украсть. Для продакшена нужна cookie `HttpOnly`.
- Ограничение попыток входа хранится в памяти одного процесса и сбрасывается при перезапуске.
- Бесплатная база Render временная (вместе с ней пропадут объявления и фото), а метки в ленте пересчитываются при каждом чтении.
- Фото хранятся в PostgreSQL: для прототипа это проще внешнего хранилища, для продакшена нужно объектное хранилище и CDN.

## Документация команды

- [Архитектура и границы модулей](docs/architecture.md)
- [Контракт HTTP API](docs/api.md)
- [Данные и обучение LightGBM](ml/README.md)

Для проверки сборки выполните `npm run build` в `frontend/`. Тесты PostgreSQL и LightGBM запускаются при наличии отдельной тестовой БД в `TEST_DATABASE_URL` и локального артефакта соответственно. В GitHub Actions эти условия настраиваются автоматически.
