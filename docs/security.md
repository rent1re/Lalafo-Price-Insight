# Отчёт по безопасности (Security Report)

Документ описывает реализованные меры защиты от инъекций, атак на аутентификацию, IDOR и вредоносных загрузок в **Lalafo Price Insight**, а также набор автоматических security-тестов.

## Сводная матрица защиты

| Вектор атаки | Реализованная защита | Где в коде | Проверка (`backend/tests/test_security_suite.py`) |
| --- | --- | --- | --- |
| **SQL-инъекции (SQLi) и LIKE wildcard** | Параметризованный SQLAlchemy ORM без raw SQL; экранирование `%` и `_` через `.contains(..., autoescape=True)`; строгие UUID-параметры и `CHECK`-ограничения в PostgreSQL | `backend/app/infrastructure/db/repositories.py`, `backend/app/infrastructure/db/users.py`, `backend/app/infrastructure/db/models.py` | `test_sqli_and_wildcard_search_do_not_leak_or_break_db`, `test_sqli_against_postgres_db`, `test_sqli_in_auth_endpoints_rejected`, `test_invalid_uuid_rejected_before_query` |
| **Подделка JWT и brute-force входа** | HS256-токены (`PyJWT` с проверкой `sub`/`exp`, отказ от `alg=none`), fail-closed без `JWT_SECRET ≥ 32` байт вне `APP_ENV=development`; пароли в `scrypt$` с солью; блокировка на 15 мин после 5 неудачных попыток (`429`) с нормализацией email | `backend/app/infrastructure/auth/tokens.py`, `backend/app/infrastructure/auth/passwords.py`, `backend/app/infrastructure/auth/attempts.py`, `backend/app/main.py` | `test_jwt_forged_alg_none_expired_and_malformed_rejected`, `test_production_fails_closed_without_strong_jwt_secret`, `test_bruteforce_lockout_normalizes_email_and_prevents_enumeration`, `test_duplicate_email_case_insensitive_and_password_never_exposed` |
| **IDOR, приватность продавца и Mass Assignment** | `owner_id` берётся только из JWT; `ConfigDict(extra="forbid")` во всех входных схемах Pydantic отклоняет лишние поля (`422`); чужое/отсутствующее удаление даёт `404`; `GET /api/sellers/{id}` не отдаёт `email`; чужое фото нельзя привязать как свой аватар (`422`) | `backend/app/presentation/schemas.py`, `backend/app/presentation/routers/listings.py`, `backend/app/presentation/routers/sellers.py`, `backend/app/application/use_cases/delete_listing.py` | `test_idor_delete_mass_assignment_and_public_seller_privacy` |
| **XSS / DOM-инъекции (SAST)** | React экранирует весь текст; во всём `frontend/src` отсутствуют `dangerouslySetInnerHTML`, `innerHTML`, `outerHTML`, `document.write`, `eval`, `new Function`; API возвращает `application/json` | `frontend/src/**/*.ts*` | `test_html_tag_payloads_served_as_json_not_html`, `test_frontend_has_no_xss_or_code_eval_sinks` |
| **Вредоносные загрузки, EXIF, SSRF и Path Traversal** | Проверка фото по бинарной сигнатуре (JPG/PNG/WebP), лимит `1 МБ` и `50` фото на аккаунт; удаление `EXIF` (GPS), `XMP`, `IPTC` и комментариев из JPEG; отдача по UUID с `X-Content-Type-Options: nosniff`; строгий regex для `photo_url` и `avatar_url` | `backend/app/application/use_cases/upload_photo.py`, `backend/app/presentation/routers/photos.py`, `backend/app/presentation/schemas.py` | `test_upload_rejects_spoofed_non_image_bytes`, `test_upload_strips_exif_sets_nosniff_and_rejects_oversize_and_traversal`, `test_upload_quota_blocks_more_than_50_photos` |
| **Command Injection / RCE / Raw SQL (SAST)** | В `backend/app` не используются `eval`, `exec`, `compile`, `os.system`, `subprocess(..., shell=True)`, `loads` и сырой `sa.text` | `backend/app/**/*.py` | `test_backend_ast_has_no_command_eval_or_raw_text_sql` |
| **CORS и граничные значения** | Доступ CORS только для origin'ов из `FRONTEND_URL`; строгая валидация цен (`strict=True`, `1..10^12`) | `backend/app/config.py`, `backend/app/main.py`, `backend/app/presentation/schemas.py` | `test_cors_never_allows_untrusted_origin`, `test_invalid_or_overflow_prices_rejected` |
| **Безопасность СУБД (ветка `feature/database`)** | Изолированный контейнер PostgreSQL 16: `pg_hba.conf`, `postgresql.hardening.conf`, TLS/SSL, генерация секретов вне Git (`init-secrets.ps1`), автопроверка `verify-security.ps1` | Ветка `origin/feature/database` (`db/`) | Скрипт `scripts/verify-security.ps1` |

## Результаты проверок
- **`pytest -q backend/tests`** (на базе `origin/develop` + `TEST_DATABASE_URL` PostgreSQL 16, включая `backend/tests/test_security_suite.py` и `ml/train.py`): **`260 passed, 1 warning in 57.01s`** (`0` ошибок, `0` пропущенных).
- **`ruff check --select F backend/tests/test_security_suite.py`:** `All checks passed!`.

## Известные упрощения прототипа (для продакшена)
1. **Хранение JWT в `localStorage`** (`frontend/src/shared/session.ts`): в продакшене рекомендуется перенести токен в `HttpOnly; Secure; SameSite` cookie.
2. **Счётчик неудачных попыток входа в памяти процесса** (`InMemoryLoginAttempts`): при нескольких инстансах счётчик выносится в Redis/БД.
3. **Внешние ссылки `source_url`:** в `ml/validate_dataset.py` ссылки проверяются на `http://`/`https://` перед загрузкой датасета; при подключении новых внешних парсеров стоит также проверять схему URL перед записью и рендером.
