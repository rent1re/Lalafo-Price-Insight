# Lalafo Price Insight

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

Из корня проекта выполните `docker compose up --build`. Откройте [ленту](http://localhost:5173) или [Swagger UI](http://localhost:8000/docs). В Compose используются PostgreSQL и медианный оценщик. Для остановки выполните `docker compose down`. Данные сохраняются в томе `pgdata`.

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

## Документация команды

- [Архитектура и границы модулей](docs/architecture.md)
- [Контракт HTTP API](docs/api.md)
- [Данные и обучение LightGBM](ml/README.md)

Для проверки сборки выполните `npm run build` в `frontend/`. Тесты PostgreSQL и LightGBM запускаются при наличии отдельной тестовой БД в `TEST_DATABASE_URL` и локального артефакта соответственно. В GitHub Actions эти условия настраиваются автоматически.
