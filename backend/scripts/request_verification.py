"""Ask old accounts (confirmed automatically by migration 0006) to confirm their email.

    python scripts/request_verification.py --dry-run
    python scripts/request_verification.py --only you@example.org
    python scripts/request_verification.py --limit 50

Settings come only from environment variables of the terminal session: DATABASE_URL,
EMAIL_PROVIDER=brevo, BREVO_API_KEY, EMAIL_FROM, APP_URL, VERIFY_EXCLUDE, DEMO_SELLER_EMAIL.
Their values are never printed; addresses appear only masked (i***@gmail.com).
Step by step for production: docs/email.md, «Старые аккаунты».
"""

import argparse
import os
import ssl
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.application.use_cases.reverify import RequestReverification  # noqa: E402
from app.application.use_cases.verify_email import SendVerification  # noqa: E402
from app.config import Settings  # noqa: E402
from app.domain.entities import mask_email  # noqa: E402

REASONS = {
    "demo": "демо-продавец",
    "excluded": "VERIFY_EXCLUDE",
    "test_domain": "тестовый домен",
    "no_mx": "домен не принимает почту (нет MX)",
    "mx_unknown": "MX не удалось проверить",
}


def tls_context():
    # Python on Windows often lacks the roots for api.brevo.com; certifi ships them.
    try:
        import certifi

        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


def build(settings: Settings, sender=None, domains=None):
    from app.infrastructure.db.session import open_database
    from app.infrastructure.db.users import SQLUserRepository
    from app.infrastructure.db.verification import SQLVerificationStore
    from app.infrastructure.email.domains import DohMailDomains
    from app.infrastructure.email.senders import BrevoEmailSender

    context = tls_context()
    engine, sessions = open_database(settings.database_url)
    if sender is None and settings.email_provider == "brevo":
        sender = BrevoEmailSender(
            settings.brevo_api_key,
            settings.email_from,
            settings.email_from_name,
            context=context,
        )
    case = RequestReverification(
        SQLUserRepository(sessions),
        SendVerification(SQLVerificationStore(sessions), sender, settings.app_url),
        domains or DohMailDomains(context=context),
    )
    return engine, case, sender


def main(argv=None, sender=None, domains=None, out=print) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry-run", action="store_true", help="показать список, ничего не менять")
    parser.add_argument("--limit", type=int, default=50, help="не больше N писем за запуск")
    parser.add_argument("--only", default="", help="один адрес (VERIFY_EXCLUDE к нему не применяется)")
    parser.add_argument("--pause", type=float, default=2.0, help="секунд между письмами")
    args = parser.parse_args(argv)

    settings = Settings.from_env()
    if not settings.database_url:
        out("DATABASE_URL не задан")
        return 2
    if not args.dry_run and sender is None:
        if settings.email_provider != "brevo" or not settings.brevo_api_key or not settings.email_from:
            out("Для отправки нужны EMAIL_PROVIDER=brevo, BREVO_API_KEY и EMAIL_FROM")
            return 2
        if settings.app_url.startswith("http://localhost"):
            out("APP_URL указывает на localhost: ссылка в письме не откроется")
            return 2
    try:
        engine, case, _ = build(settings, sender, domains)
    except Exception as exc:  # never echo the connection string
        out(f"Не удалось подключиться: {type(exc).__name__}")
        return 1
    try:
        plan = case.plan(
            os.getenv("VERIFY_EXCLUDE", ""), os.getenv("DEMO_SELLER_EMAIL", ""), args.only
        )
        out(f"Подтверждены миграцией: {len(plan.send) + len(plan.skipped)}")
        for item in plan.skipped:
            out(f"  пропуск  {mask_email(item.user.email):28} {item.user.display_name!r:24} {REASONS[item.reason]}")
        batch = plan.send[: max(0, args.limit)]
        for user in plan.send:
            mark = "письмо  " if user in batch else "позже   "
            out(f"  {mark} {mask_email(user.email):28} {user.display_name!r:24}")
        out(f"Получат письмо в этом запуске: {len(batch)} (лимит {args.limit}), позже: {len(plan.send) - len(batch)}")
        if args.only and not plan.send and not plan.skipped:
            out("Этот адрес не найден среди подтверждённых миграцией (уже подтверждён письмом или неверный адрес)")
        if args.dry_run:
            out("--dry-run: ничего не изменено и не отправлено")
            return 0
        report = case.run(batch, args.limit, args.pause)
        out(f"Отправлено: {report.sent}, отложено (лимит частоты): {report.rate_limited}")
        if report.failed:
            out("Остановлено: провайдер не принял письмо. Этот пользователь остался подтверждённым.")
            return 1
        return 0
    except Exception as exc:
        out(f"Ошибка: {type(exc).__name__}. Изменения по текущему пользователю отменены.")
        return 1
    finally:
        engine.dispose()


if __name__ == "__main__":
    sys.exit(main())
