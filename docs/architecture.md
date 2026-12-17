# Архитектура Lalafo Price Insight

Стрелка на схеме означает зависимость в исходном коде. Все реализации выбираются в [main.py](../backend/app/main.py) при старте FastAPI.

```mermaid
flowchart LR
  UI[React] -->|HTTP| P[Presentation]
  P --> A[Application]
  I[Infrastructure] -->|реализует порты| A
  I --> D[Domain]
  A --> D
  M[main.py] --> P
  M --> I
  M --> A
  M --> D
```

| Модуль в backend/app | Ответственность | Пример изменения |
| --- | --- | --- |
| domain | Сущности Listing и User, Condition, ListingSource, PriceEstimate (с quick_sale_price) и правила PriceLabeler | Поменять пороги меток в services.py |
| application | Сценарии (объявления, оценка, регистрация и вход), DTO и порты | Добавить фильтр в ListListings и ListingRepository |
| infrastructure | Хранилища (SQL и память), рыночные данные и сид, хэши паролей, JWT, адаптеры оценки | Подключить новый артефакт через PriceEstimator |
| presentation | Проверка HTTP-входа, схемы, маршруты и получение сценариев | Добавить параметры запроса и задокументировать их |
| main.py | Сборка зависимостей, обработка ошибок, запуск и освобождение ресурсов | Выбрать адаптер по настройке |

[Тест границ](../backend/tests/test_architecture.py) проверяет импорты слоёв. Домен использует стандартную библиотеку Python. Объект Listing не импортирует DTO, преобразование выполняет CreateListing.

## Путь объявления

1. Форма отправляет характеристики в POST /api/estimate. Хук отменяет предыдущий запрос при изменении полей. Цена продавца не участвует в оценке, по ней только считается метка. В ответе есть цена для быстрой продажи и похожие объявления.
2. При публикации get_current_user проверяет JWT и выдаёт User. Pydantic проверяет вход. CreateListing создаёт Listing с UUID. EstimatePrice проверяет категорию, запрашивает оценку и вызывает доменное правило.
3. После успешной оценки репозиторий сохраняет объявление. Ошибка оценки оставляет хранилище без изменений. Ответ включает вычисленную рыночную цену и метку.
4. ListListings сначала выбирает страницу из хранилища, затем рассчитывает метки тем же методом. С параметром label отбор по метке идёт до пагинации: хранилище читается пачками по 100. Смена модели меняет метки уже опубликованных объявлений при следующем чтении.
5. GetListing открывает объявление по id: та же оценка и метка, что в ленте, плюс диапазон и похожие. Токен необязателен: get_optional_user отдаёт пользователя или None, и сценарий считает is_owner. Удалённое и несуществующее объявление дают 404.
6. UploadPhoto проверяет размер, сигнатуру и лимит на пользователя, вырезает метаданные JPEG и сохраняет фото через PhotoStorage. Объявление хранит только путь `/api/photos/<id>.<ext>`.
7. DeleteListing удаляет только объявление владельца и возвращает признак удаления. HTTP-слой преобразует его в 204 или 404, так что чужое объявление неотличимо от несуществующего.

## Точки подключения

| Порт | Реализации | Выбор |
| --- | --- | --- |
| ListingRepository | InMemoryListingRepository, SQLListingRepository | Без DATABASE_URL используется память одного процесса. Для PostgreSQL задан URL в Compose |
| CategoryRepository | StaticCategories | Список в infrastructure/db/seed.py должен совпадать с категориями датасета |
| PriceEstimator | StubEstimator, BaselineEstimator, LgbmEstimator | ESTIMATOR принимает stub, baseline или lgbm |
| MarketDataRepository | SQLMarketData | Есть DATABASE_URL: lalafo при ≥ 50 строках, иначе synthetic. Без БД строки берутся из CSV |
| SimilarListings | RowsSimilarListings | Похожие объявления из тех же рыночных строк, что и оценка |
| UserRepository | SQLUserRepository, InMemoryUserRepository | Как ListingRepository |
| PhotoStorage | SQLPhotoStorage, InMemoryPhotoStorage | Как ListingRepository |
| PasswordHasher, TokenService, LoginAttempts | ScryptPasswordHasher, JwtTokenService, InMemoryLoginAttempts | JWT_SECRET обязателен вне APP_ENV=development |

SQLAlchemy открывает сессию на операцию. Схему PostgreSQL создаёт только Alembic (`backend/migrations`, `alembic upgrade head` в `start.sh`), create_all работает лишь для SQLite в тестах. Одна таблица listings хранит и объявления пользователей, и рыночные данные. Их разделяет поле source, а CHECK требует владельца только у source=user. Оценщик строится один раз при старте из рыночных строк, поэтому новые объявления пользователей на оценку не влияют.

```mermaid
flowchart LR
  CSV[ml/data/demo.csv и listings.csv] -->|seed_market| DB[(listings)]
  U[Пользователь] -->|POST /listings, source=user| DB
  DB -->|lalafo или synthetic| E[BaselineEstimator]
  DB -->|те же строки| S[RowsSimilarListings]
```

## Фронтенд

- `src/api` содержит HTTP-клиент. Vite проксирует /api на API_TARGET.
- `src/entities` описывает данные и русские подписи.
- `src/features` содержит форму, хук оценки, карточку объявления и фильтры.
- Фильтры ленты (`q`, `category`, `label`, `condition`, `price_min`, `price_max`, `sort`, `page`) живут только в адресе (`features/search-filters/url.ts`): лента читает их из URL, любое изменение — новая запись истории, поэтому работают «назад», F5 и прямые ссылки, а логотип сбрасывает фильтры.
- `src/pages/FeedPage.tsx` объединяет поиск и ленту. Форма открывается из main.tsx. Общий формат цен находится в shared/ui.

## Дальнейшая работа

Автоматический сбор Lalafo без письменного разрешения запрещён соглашением (docs/data-collection.md). Реальные данные попадают в систему только как ml/data/listings.csv через сид. При росте ленты стоит измерить время оценки страницы и добавить пакетную обработку, если одиночные вызовы модели станут узким местом.
