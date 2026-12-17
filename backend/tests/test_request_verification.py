"""scripts/request_verification.py: old accounts confirmed by migration 0006 get a real link."""

import importlib.util
import re
from datetime import datetime, timezone
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text

from app.application.ports import EmailDeliveryFailed, EmailSender, MailDomains
from app.application.use_cases.reverify import is_test_domain, parse_exclude
from app.domain.entities import VIA_EMAIL, VIA_MIGRATION, User
from app.infrastructure.db.session import open_database
from app.infrastructure.db.users import SQLUserRepository

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "request_verification.py"
spec = importlib.util.spec_from_file_location("request_verification", SCRIPT)
script = importlib.util.module_from_spec(spec)
spec.loader.exec_module(script)

OLD = datetime(2026, 12, 10, 9, 0, tzinfo=timezone.utc)


class Sender(EmailSender):
    def __init__(self, fail_on: str = ""):
        self.sent, self.fail_on = [], fail_on

    def send(self, to, subject, text, html):
        if to == self.fail_on:
            raise EmailDeliveryFailed("Brevo 400: sender not verified")
        self.sent.append((to, text))


class Domains(MailDomains):
    def __init__(self):
        self.asked = []

    def accepts_mail(self, domain):
        self.asked.append(domain)
        return {"nomx.kg": False, "dnsdown.kg": None}.get(domain, True)


@pytest.fixture
def db(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'r.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setenv("APP_URL", "https://site.example")
    monkeypatch.delenv("VERIFY_EXCLUDE", raising=False)
    monkeypatch.delenv("DEMO_SELLER_EMAIL", raising=False)
    engine, sessions = open_database(url)
    users = SQLUserRepository(sessions)

    def add(email, name="Продавец", via=VIA_MIGRATION):
        user = users.add(User(email, "hash", display_name=name, created_at=OLD))
        if via:
            users.set_verification(user.id, OLD, via)
        return user

    yield users, add
    engine.dispose()


def run(args, sender=None, domains=None):
    lines = []
    code = script.main(args, sender=sender, domains=domains or Domains(), out=lines.append)
    return code, "\n".join(lines)


def state(users, email):
    u = users.by_email(email)
    return u.email_verified, u.email_verified_via


def test_dry_run_changes_nothing_and_shows_only_masks(db):
    users, add = db
    add("ivan.petrov@gmail.com", "Иван")
    add("anna@mail.ru")
    sender = Sender()
    code, out = run(["--dry-run"], sender)
    assert code == 0 and sender.sent == []
    assert state(users, "ivan.petrov@gmail.com") == (True, VIA_MIGRATION)
    assert "i***@gmail.com" in out and "a***@mail.ru" in out
    assert "ivan.petrov" not in out and "anna@" not in out
    assert "Получат письмо в этом запуске: 2" in out


def test_send_resets_status_and_mails_a_link_once(db):
    users, add = db
    add("ivan@gmail.com")
    sender = Sender()
    assert run([], sender)[0] == 0
    assert state(users, "ivan@gmail.com") == (False, "")
    assert [to for to, _ in sender.sent] == ["ivan@gmail.com"]
    assert "https://site.example/verify-email?token=" in sender.sent[0][1]
    # A second run finds nobody: the account is no longer «confirmed by migration».
    code, out = run([], sender)
    assert code == 0 and len(sender.sent) == 1 and "Подтверждены миграцией: 0" in out


def test_demo_seller_and_exclusions_are_never_touched(db, monkeypatch):
    users, add = db
    add("demo@seller.kg", "Демо продавец")
    add("demo2@gmail.com", "Витрина")
    add("owner@gmail.com", "Илья")
    add("uz@gmail.com", "uzbekistan")
    add("ok@gmail.com")
    monkeypatch.setenv("DEMO_SELLER_EMAIL", "Demo2@Gmail.com")
    monkeypatch.setenv("VERIFY_EXCLUDE", "owner@gmail.com, uzbekistan ,")
    sender = Sender()
    code, out = run([], sender)
    assert code == 0 and [to for to, _ in sender.sent] == ["ok@gmail.com"]
    for email in ["demo@seller.kg", "demo2@gmail.com", "owner@gmail.com", "uz@gmail.com"]:
        assert state(users, email) == (True, VIA_MIGRATION)
    assert out.count("демо-продавец") == 2 and out.count("VERIFY_EXCLUDE") == 2


def test_test_domains_and_domains_without_mx_are_skipped(db):
    users, add = db
    for email in ["a@example.com", "b@test.com", "c@mailinator.com", "d@shop.test",
                  "e@nomx.kg", "f@dnsdown.kg", "g@gmail.com"]:
        add(email)
    sender, domains = Sender(), Domains()
    code, out = run([], sender, domains)
    assert [to for to, _ in sender.sent] == ["g@gmail.com"]
    assert "example.com" not in domains.asked  # obvious test domains need no DNS
    assert out.count("тестовый домен") == 4 and "нет MX" in out and "не удалось проверить" in out
    assert state(users, "e@nomx.kg") == (True, VIA_MIGRATION)


def test_limit_is_respected(db):
    users, add = db
    for i in range(5):
        add(f"user{i}@gmail.com")
    sender = Sender()
    code, out = run(["--limit", "2", "--pause", "0"], sender)
    assert code == 0 and len(sender.sent) == 2 and "позже: 3" in out
    assert len(users.verified_by_migration()) == 3
    run(["--limit", "2", "--pause", "0"], sender)
    assert len(sender.sent) == 4


def test_pause_between_letters(db, monkeypatch):
    _, add = db
    for i in range(3):
        add(f"p{i}@gmail.com")
    pauses = []
    monkeypatch.setattr("app.application.use_cases.reverify.time.sleep", pauses.append)
    run(["--pause", "1.5"], Sender())
    assert pauses == [1.5, 1.5]


def test_only_one_address_even_if_excluded_but_never_the_demo(db, monkeypatch):
    users, add = db
    add("owner@gmail.com", "Илья")
    add("other@gmail.com")
    add("demo@gmail.com", "Демо продавец")
    monkeypatch.setenv("VERIFY_EXCLUDE", "owner@gmail.com")
    sender = Sender()
    code, out = run(["--only", "Owner@Gmail.com"], sender)
    assert code == 0 and [to for to, _ in sender.sent] == ["owner@gmail.com"]
    assert state(users, "other@gmail.com") == (True, VIA_MIGRATION)
    run(["--only", "demo@gmail.com"], sender)
    assert len(sender.sent) == 1 and state(users, "demo@gmail.com") == (True, VIA_MIGRATION)
    code, out = run(["--only", "nobody@gmail.com"], sender)
    assert "не найден" in out


def test_provider_error_stops_and_keeps_the_user_confirmed(db):
    users, add = db
    add("a@gmail.com")
    add("b@gmail.com")
    add("c@gmail.com")
    sender = Sender(fail_on="b@gmail.com")
    code, out = run(["--pause", "0"], sender)
    assert code == 1 and "Остановлено" in out
    assert state(users, "a@gmail.com") == (False, "")
    assert state(users, "b@gmail.com") == (True, VIA_MIGRATION)
    assert state(users, "c@gmail.com") == (True, VIA_MIGRATION)
    assert "b@gmail.com" not in out and "400" not in out


def test_link_from_the_letter_confirms_by_email(db):
    from app.application.use_cases.verify_email import VerifyEmail
    from app.infrastructure.db.verification import SQLVerificationStore

    users, add = db
    add("ivan@gmail.com")
    sender = Sender()
    run([], sender)
    token = re.search(r"token=([\w-]+)", sender.sent[0][1]).group(1)
    store = SQLVerificationStore(users.sessions)

    class Tokens:
        def issue(self, user_id):
            return "t"

    VerifyEmail(store, users, Tokens()).execute(token)
    assert state(users, "ivan@gmail.com") == (True, VIA_EMAIL)


def test_real_run_needs_provider_settings(db, monkeypatch):
    _, add = db
    add("ivan@gmail.com")
    monkeypatch.delenv("EMAIL_PROVIDER", raising=False)
    lines = []
    assert script.main([], out=lines.append, domains=Domains()) == 2
    assert "EMAIL_PROVIDER=brevo" in lines[0]


def test_settings_values_are_never_printed(db, monkeypatch):
    _, add = db
    add("ivan@gmail.com")
    monkeypatch.setenv("BREVO_API_KEY", "xkeysib-secret-value")
    code, out = run(["--dry-run"])
    assert "xkeysib" not in out and "sqlite:///" not in out


def test_bad_database_url_does_not_echo_it(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:s3cret@db.invalid:5432/x")
    lines = []
    code = script.main(["--dry-run"], out=lines.append, domains=Domains())
    assert code == 1 and "s3cret" not in "\n".join(lines)


@pytest.mark.parametrize(
    ("domain", "test"),
    [("gmail.com", False), ("mail.ru", False), ("example.org", True), ("shop.local", True),
     ("localhost", True), ("test.kg", True), ("yopmail.com", True), ("", True)],
)
def test_is_test_domain(domain, test):
    assert is_test_domain(domain) is test


def test_parse_exclude():
    assert parse_exclude(" A@Gmail.com, 321321 ,,uzbekistan") == (
        {"a@gmail.com"},
        {"321321", "uzbekistan"},
    )


def test_migration_0008_tells_email_from_migration(tmp_path):
    from alembic import command
    from alembic.config import Config

    url = f"sqlite:///{tmp_path / 'm.db'}"
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", url)
    config.attributes["configure_logger"] = False
    command.upgrade(config, "0007_photo_vectors")
    engine = create_engine(url)
    with engine.begin() as conn:
        for uid, email, verified in [("1" * 32, "old@x.kg", True), ("2" * 32, "link@x.kg", True),
                                     ("3" * 32, "new@x.kg", False)]:
            conn.execute(text(
                "INSERT INTO users (id, email, password_hash, created_at, email_verified_at) "
                "VALUES (:id, :e, 'h', '2026-12-10 09:00:00', :v)"),
                {"id": uid, "e": email, "v": "2026-12-10 09:00:00" if verified else None})
        conn.execute(text(
            "INSERT INTO email_verifications (token_hash, user_id, created_at, expires_at, used_at) "
            "VALUES ('h', :id, '2026-12-17 10:00:00', '2026-12-18 10:00:00', '2026-12-17 10:05:00')"),
            {"id": "2" * 32})
    command.upgrade(config, "head")
    with engine.connect() as conn:
        rows = dict(conn.execute(text("SELECT email, email_verified_via FROM users")).all())
    assert rows == {"old@x.kg": "migration", "link@x.kg": "email", "new@x.kg": None}
    command.downgrade(config, "0007_photo_vectors")
