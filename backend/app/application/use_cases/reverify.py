"""Ask accounts confirmed by migration 0006 to confirm their email for real.

Used by backend/scripts/request_verification.py. Every address that is not clearly real is
left alone: test domains, domains without MX records, the demo seller, the exclusion list.
"""

import time
from dataclasses import dataclass, replace
from typing import Callable
from app.application.ports import EmailDeliveryFailed, MailDomains, UserRepository
from app.domain.entities import VIA_MIGRATION, User, normalize_email
from .verify_email import SendVerification, TooManyEmails

DEMO_SELLER_NAME = "Демо продавец"
# Reserved, test and throwaway domains: a message there bounces or reaches nobody,
# and bounces hurt the sender reputation.
TEST_DOMAINS = {
    "example.com", "example.org", "example.net", "example.ru",
    "test.com", "test.ru", "test.kg", "testing.com", "localhost",
    "mailinator.com", "guerrillamail.com", "sharklasers.com", "10minutemail.com",
    "tempmail.com", "temp-mail.org", "yopmail.com", "trashmail.com", "dispostable.com",
    "fakeinbox.com", "maildrop.cc", "getnada.com", "throwawaymail.com", "mail.test",
}
TEST_SUFFIXES = (".test", ".example", ".invalid", ".localhost", ".local")


@dataclass(frozen=True)
class Skipped:
    user: User
    reason: str  # demo, excluded, test_domain, no_mx, mx_unknown


@dataclass(frozen=True)
class Plan:
    send: list[User]
    skipped: list[Skipped]


@dataclass(frozen=True)
class Report:
    sent: int
    failed: int  # stopped on this one; it stays confirmed
    rate_limited: int  # already got a link within the hour; left as is


def domain_of(email: str) -> str:
    return email.rsplit("@", 1)[-1].lower() if "@" in email else ""


def is_test_domain(domain: str) -> bool:
    return (
        not domain
        or "." not in domain
        or domain in TEST_DOMAINS
        or domain.endswith(TEST_SUFFIXES)
        or domain.split(".")[0] in {"test", "example", "fake", "invalid"}
    )


def parse_exclude(value: str) -> tuple[set[str], set[str]]:
    """VERIFY_EXCLUDE: comma separated; an entry with @ is an email, otherwise a display name."""
    emails, names = set(), set()
    for item in (x.strip() for x in value.split(",")):
        if not item:
            continue
        if "@" in item:
            emails.add(normalize_email(item))
        else:
            names.add(item.casefold())
    return emails, names


class RequestReverification:
    def __init__(
        self,
        users: UserRepository,
        send: SendVerification,
        domains: MailDomains,
        sleep: Callable[[float], None] | None = None,
    ):
        self.users, self.send_link, self.domains = users, send, domains
        self.sleep = sleep or time.sleep

    def plan(
        self,
        exclude: str = "",
        demo_email: str = "",
        only: str = "",
    ) -> Plan:
        """Who would get a letter. only: one address; VERIFY_EXCLUDE does not apply to it,
        the demo seller and the domain checks still do."""
        emails, names = parse_exclude(exclude)
        demo = normalize_email(demo_email) if demo_email else ""
        wanted = normalize_email(only) if only else ""
        send, skipped, mx = [], [], {}
        for user in self.users.verified_by_migration():
            if wanted and user.email != wanted:
                continue
            domain = domain_of(user.email)
            if user.display_name == DEMO_SELLER_NAME or (demo and user.email == demo):
                reason = "demo"
            elif not wanted and (
                user.email in emails or user.display_name.casefold() in names
            ):
                reason = "excluded"
            elif is_test_domain(domain):
                reason = "test_domain"
            else:
                if domain not in mx:
                    mx[domain] = self.domains.accepts_mail(domain)
                reason = {True: "", False: "no_mx", None: "mx_unknown"}[mx[domain]]
            if reason:
                skipped.append(Skipped(user, reason))
            else:
                send.append(user)
        return Plan(send, skipped)

    def run(self, users: list[User], limit: int, pause: float) -> Report:
        """Send the links, at most limit, pause seconds apart. Stops at the first provider error.

        For each user: drop the automatic confirmation, send, and put it back if the provider
        refused, so nobody is left unconfirmed without a letter.
        """
        sent = rate_limited = 0
        for user in users[: max(0, limit)]:
            if sent:
                self.sleep(pause)
            self.users.set_verification(user.id, None, "")
            try:
                self.send_link.execute(replace(user, email_verified_at=None, email_verified_via=""))
            except TooManyEmails:
                self.users.set_verification(user.id, user.email_verified_at, VIA_MIGRATION)
                rate_limited += 1
                continue
            except EmailDeliveryFailed:
                self.users.set_verification(user.id, user.email_verified_at, VIA_MIGRATION)
                return Report(sent, 1, rate_limited)
            except Exception:
                self.users.set_verification(user.id, user.email_verified_at, VIA_MIGRATION)
                raise
            sent += 1
        return Report(sent, 0, rate_limited)
