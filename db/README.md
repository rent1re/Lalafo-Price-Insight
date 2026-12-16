# Lalafo ML & AI Bot Database (Hardened)

Защищённая сборка **PostgreSQL 16 + SQLAlchemy 2.0 + Alembic** для хранения объявлений, характеристик, истории цен, логов парсинга и предсказаний ML/ИИ-бота проекта **Lalafo**.

## Реализованные меры защиты

1. **Обязательный TLS (SSL) для всех сетевых подключений:**
   - При старте контейнера автоматически генерируется сертификат (`server.crt` / `server.key` в изолированном томе `pg_ssl` с правами `600`).
   - В `pg_hba.conf` все незашифрованные TCP-подключения (`hostnossl`) отклоняются (`reject`), разрешён только `hostssl`.
2. **Аутентификация `scram-sha-256`:**
   - Никаких `trust` или `md5` — только `scram-sha-256`.
   - Никаких паролей по умолчанию в коде или `docker-compose.yml` — все секреты генерируются скриптом в `.env` (исключён из Git).
3. **Принцип минимальных привилегий (разделение ролей):**
   - `lalafo_admin` — суперпользователь только для инициализации/экстренного администрирования (не используется приложением).
   - `lalafo_migrator` — владелец схемы `public` (`NOSUPERUSER`), запускает миграции Alembic.
   - `lalafo_app` — роль для `backend` и ИИ-бота (`NOSUPERUSER`, лимит 30 соединений, `statement_timeout = 15s`, без прав `DROP/ALTER/TRUNCATE`, таблицы `listing_price_history` и `price_predictions` в режиме append-only без `UPDATE/DELETE`, нет доступа к `alembic_version`).
   - `lalafo_ml_reader` — строго read-only роль (`default_transaction_read_only = on`) для обучения ML-моделей.
   - У `PUBLIC` отозваны права `CONNECT` на БД и `CREATE` на схему `public`.
4. **Hardening контейнеров Docker:**
   - `no-new-privileges:true`, `cap_drop: [ALL]` (минимальный `cap_add` только для `db`), `read_only: true` + non-root `appuser` для `migrator`, лимиты памяти/PID (`mem_limit`, `pids_limit`) и ротация логов.
   - Публикация портов только на `127.0.0.1` (`5433` для Postgres, `5050` для pgAdmin).
   - Веб-панель `pgadmin` вынесена в отдельный профиль `admin` и требует логин + мастер-пароль (`SERVER_MODE=True`, `MASTER_PASSWORD_REQUIRED=True`).
5. **Аудит и защита от DoS:**
   - Включены `log_connections`, `log_disconnections`, `log_statement = 'ddl'`, `log_lock_waits`, `log_min_duration_statement = 1000`, `idle_in_transaction_session_timeout = 15s–30s`.

## Перезапуск с усиленной защитой

> **Важно:** если ранее уже был запущен старый том `pgdata` с демо-паролем `local_demo`, его нужно пересоздать, чтобы применились новые роли, `scram-sha-256` и `pg_hba.conf`.

1. Сгенерируйте случайные криптостойкие пароли в `.env` (если `.env` ещё не создан):
   ```powershell
   .\scripts\init-secrets.ps1
   ```
2. Удалите старый демо-том и запустите защищённый стек:
   ```powershell
   docker compose down -v
   docker compose up --build -d
   ```
3. Проверьте логи мигратора и прогоните автопроверку безопасности:
   ```powershell
   docker compose logs migrator
   .\scripts\verify-security.ps1
   ```

## Подключение из приложений и pgAdmin

Все пароли и готовые строки подключения (`DATABASE_URL`, `ML_DATABASE_URL`, `PGADMIN_DEFAULT_PASSWORD`) находятся в вашем локальном файле `.env`.

- **Backend / ИИ-бот:** используйте `DATABASE_URL` из `.env` (роль `lalafo_app`, `?sslmode=require`).
- **ML-обучение:** используйте `ML_DATABASE_URL` из `.env` (роль `lalafo_ml_reader`, `?sslmode=require`).
- **Десктопный pgAdmin 4 / DBeaver:**
  - Host: `127.0.0.1`, Port: `5433`, Database: `lalafo`
  - SSL mode: **Require**
  - Username: `lalafo_ml_reader` (для безопасного просмотра) или `lalafo_admin` (для администрирования), пароль — из `.env`.
- **Веб-панель pgAdmin 4 (при необходимости):**
  ```powershell
  docker compose --profile admin up -d
  ```
  Откройте `http://127.0.0.1:5050` и войдите с `PGADMIN_DEFAULT_EMAIL` / `PGADMIN_DEFAULT_PASSWORD` из `.env`.
