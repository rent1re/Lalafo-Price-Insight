import json
import logging
import urllib.error
import urllib.request
from app.application.ports import EmailDeliveryFailed, EmailSender
from app.domain.entities import mask_email

log = logging.getLogger("uvicorn.error")

BREVO_URL = "https://api.brevo.com/v3/smtp/email"


class ConsoleEmailSender(EmailSender):
    """Development, tests and a server without a provider key: the message goes to the log.

    The address is masked. The text, with its sign-in link, is printed only when show_text is set
    (development or EMAIL_PROVIDER=console): on a server the link would let log readers sign in.
    """

    def __init__(self, show_text: bool = True):
        self.show_text = show_text
        self.sent: list[tuple[str, str, str]] = []  # (to, subject, text), read by tests

    def send(self, to, subject, text, html):
        self.sent.append((to, subject, text))
        body = text if self.show_text else "(text hidden: set EMAIL_PROVIDER)"
        log.info("Email to %s, not sent (no provider): %s\n%s", mask_email(to), subject, body)


class BrevoEmailSender(EmailSender):
    """Brevo transactional API over HTTPS: Render's free plan blocks outgoing SMTP."""

    def __init__(
        self,
        api_key: str,
        sender_email: str,
        sender_name: str,
        timeout: float = 10,
        context=None,  # ssl.SSLContext; scripts on Windows pass certifi's CA bundle
    ):
        if not api_key or not sender_email:
            raise ValueError("BREVO_API_KEY and EMAIL_FROM are required for EMAIL_PROVIDER=brevo")
        self.api_key, self.timeout, self.context = api_key, timeout, context
        self.sender = {"email": sender_email, "name": sender_name}

    def send(self, to, subject, text, html):
        body = json.dumps(
            {
                "sender": self.sender,
                "to": [{"email": to}],
                "subject": subject,
                "textContent": text,
                "htmlContent": html,
            }
        ).encode()
        request = urllib.request.Request(
            BREVO_URL,
            data=body,
            method="POST",
            headers={
                "api-key": self.api_key,
                "content-type": "application/json",
                "accept": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(
                request, timeout=self.timeout, context=self.context
            ) as response:
                status = response.status
        except urllib.error.HTTPError as exc:
            # Brevo's error text names the problem (bad key, unverified sender), not the recipient.
            detail = exc.read(300).decode("utf-8", "replace")
            raise EmailDeliveryFailed(f"Brevo {exc.code}: {detail}") from None
        except (urllib.error.URLError, TimeoutError) as exc:
            raise EmailDeliveryFailed(f"Brevo unreachable: {exc}") from None
        if status >= 300:
            raise EmailDeliveryFailed(f"Brevo {status}")
        log.info("Verification email sent to %s", mask_email(to))
