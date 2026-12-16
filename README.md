# Lalafo Price Insight

**Живое демо:** <ссылка> · **API:** <ссылка>/docs · [Как развернуть](#деплой)

A prototype feature for the Lalafo marketplace, built at Hack Bishkek (Track 3: Lalafo Challenge).

## Problem
Sellers don't know the real market price when posting a listing, so they price at random: items sit unsold for months or go for too little. Buyers can't quickly tell whether a price is fair.

## Solution
- **For sellers:** when posting a listing, an ML model shows the average market price and a recommended range.
- **For buyers:** every item in search gets a price label: below market, average, or overpriced.
- **Data:** trained on a database of Lalafo listings, with planned parsing of other Bishkek marketplaces.
- **Prototype:** Lalafo-style UI where you can add and delete listings and see the price estimate update instantly.

## Team
5 people: ML and lead, backend and DB, frontend, designer, pitcher.

## Локальный запуск

Из корня проекта выполните `docker compose up --build`. Откройте [ленту](http://localhost:5173) или [Swagger UI](http://localhost:8000/docs). По умолчанию в Compose используются PostgreSQL 16, `ESTIMATOR=baseline` и `DATASET=demo.csv`. Для остановки выполните `docker compose down`. Данные сохраняются в томе `pgdata`.

### Запуск с `DATASET=listings.csv` и `ESTIMATOR=lgbm`

1. Подготовьте очищенную выборку [ml/data/listings.csv](ml/data/listings.csv) по инструкции из [ml/README.md](ml/README.md#реальная-выборка-и-проверка-точности) (`python ml/validate_dataset.py ml/data/raw/sample.csv --out ml/data/listings.csv`).
2. Задайте `DATASET` и `ESTIMATOR` (`baseline` или `lgbm`; при `lgbm` сервис `train` автоматически обучит `model.joblib` на выбранном `DATASET` перед запуском API):
   - **bash:**
     ```sh
     DATASET=listings.csv ESTIMATOR=lgbm docker compose up --build
     ```
   - **PowerShell:**
     ```powershell
     $env:DATASET = "listings.csv"
     $env:ESTIMATOR = "lgbm"
     docker compose up --build
     ```
3. Откройте [ленту](http://localhost:5173) и [Swagger UI](http://localhost:8000/docs). Для возврата к значениям по умолчанию в PowerShell очистите переменные: `Remove-Item Env:DATASET, Env:ESTIMATOR -ErrorAction SilentlyContinue`.

Для проверки создайте объявление «Смартфоны → Apple → Б/у» с названием «iPhone 17 Pro Max 256 ГБ» за 70 000 сом. Оценка составит 90 000 сом. Блок оценки обновится после паузы в 500 мс. После публикации в ленте появится метка «Ниже рынка».

**Демо использует 1 320 синтетических объявлений.** В [каталоге](ml/data/catalog.csv) 51 модель и 66 конфигураций. **Все суммы указаны в сомах.** Цены не отражают рынок Бишкека. Авторизации нет, любой клиент API может удалять объявления. Запускайте прототип локально.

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

Точность оценки измеряется только на реальных объявлениях, собранных вручную со ссылками на источник. Порядок сбора описан в [ml/README.md](ml/README.md#реальная-выборка-и-проверка-точности). На синтетических данных модель не оценивается.

| Оценщик | Объявлений в отложенной выборке | MAE, сом | MAPE | В пределах ±15% |
| --- | ---: | ---: | ---: | ---: |
| baseline | — | — | — | — |
| lgbm | — | — | — | — |

Пока реальная выборка не собрана, цифр нет, а интерфейс помечен «демо на тестовых данных». После `python ml/evaluate.py` перенесите сюда таблицу из [docs/validation.md](docs/validation.md).

## Деплой

Схема: фронтенд на Vercel, бэкенд в Docker на Render, PostgreSQL на Render или Neon. Production собирается из ветки `main`, остальные ветки дают preview-ссылки.

### 1. База данных

- **Render:** New → PostgreSQL, регион тот же, что у бэкенда. Скопируйте **Internal Database URL**, если бэкенд тоже на Render, иначе External.
- **Neon:** создайте проект и скопируйте строку подключения. В ней уже есть `?sslmode=require`, оставьте его.

Строки вида `postgres://` и `postgresql://` подходят как есть: бэкенд сам переключит их на драйвер psycopg 3. Таблицы создаются при первом запуске.

### 2. Бэкенд на Render

1. New → Web Service → подключите этот репозиторий.
2. Language: **Docker**, Branch: `main`, Root Directory: пусто (корень репозитория).
3. Dockerfile Path: `backend/Dockerfile`, Docker Build Context Directory: `.`. Последняя стадия `prod` запускает uvicorn на порту из `PORT`.
4. Health Check Path: `/api/health`.
5. Переменные окружения:

| Переменная | Значение |
| --- | --- |
| `ESTIMATOR` | `baseline` |
| `DATASET` | `demo.csv` или `listings.csv`, когда появятся реальные данные |
| `DATABASE_URL` | строка подключения из шага 1 |
| `FRONTEND_URL` | адрес Vercel из шага 3, без слэша в конце. Несколько адресов через запятую |

6. Deploy. Проверьте `https://<сервис>.onrender.com/api/health`: ответ `{"status":"ok"}`.

Бесплатный сервис Render засыпает без запросов и просыпается до минуты. Перед показом откройте `/api/health`.

### 3. Фронтенд на Vercel

1. Add New… → Project → импортируйте этот репозиторий.
2. Root Directory: `frontend`, Framework Preset: **Vite**, Build Command: `npm run build`, Output Directory: `dist`.
3. Переменная `VITE_API_URL`: адрес бэкенда из шага 2 без слэша в конце, например `https://lalafo-price-insight-api.onrender.com`.
4. Deploy. Затем вставьте адрес `*.vercel.app` в `FRONTEND_URL` на Render и перезапустите бэкенд.

`VITE_API_URL` вшивается при сборке: после изменения нужен Deployments → … → Redeploy. Судьям даём короткий production-домен `*.vercel.app`. Проверьте Settings → Deployment Protection и откройте ссылку в приватном окне и с телефона.

Шаблоны переменных лежат в [backend/.env.example](backend/.env.example) и [frontend/.env.example](frontend/.env.example). Файлы `.env` в git не попадают.

**Внимание:** авторизации нет, любой посетитель публичного демо может создавать и удалять объявления.

## Документация команды

- [Архитектура и границы модулей](docs/architecture.md)
- [Контракт HTTP API](docs/api.md)
- [Данные и обучение LightGBM](ml/README.md)

Для проверки сборки выполните `npm run build` в `frontend/`. Тесты PostgreSQL и LightGBM запускаются при наличии отдельной тестовой БД в `TEST_DATABASE_URL` и локального артефакта соответственно. В GitHub Actions эти условия настраиваются автоматически.
