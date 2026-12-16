from email.message import EmailMessage
import json
import logging
import smtplib
import urllib.request
from app.application.ports import EmailSender

log = logging.getLogger("uvicorn.error")


class LogEmailSender(EmailSender):
    """Logs verification codes ONLY in development; never logs codes in production."""

    def __init__(self, is_development: bool):
        self.is_development = is_development

    def send_verification_code(self, email: str, code: str) -> None:
        if self.is_development:
            log.info("[DEV EMAIL] verification code for %s: %s", email, code)


class SmtpEmailSender(EmailSender):
    """Sends verification codes over SMTP with STARTTLS."""

    def __init__(
        self,
        *,
        host: str,
        port: int,
        username: str,
        password: str,
        sender: str,
    ):
        self.host = host
        self.port = port
        self.username = username
        self.password = password
        self.sender = sender

    def send_verification_code(self, email: str, code: str) -> None:
        msg = EmailMessage()
        msg["Subject"] = "Код подтверждения Lalafo Price Insight"
        msg["From"] = self.sender
        msg["To"] = email
        msg.set_content(f"Ваш код подтверждения: {code}\nКод действует 15 минут.")
        with smtplib.SMTP(self.host, self.port, timeout=10) as smtp:
            smtp.starttls()
            if self.username:
                smtp.login(self.username, self.password)
            smtp.send_message(msg)


class ResendEmailSender(EmailSender):
    """Sends verification codes via Resend HTTPS API."""

    def __init__(self, *, api_key: str, sender: str):
        self.api_key = api_key
        self.sender = sender

    def send_verification_code(self, email: str, code: str) -> None:
        payload = json.dumps(
            {
                "from": self.sender,
                "to": [email],
                "subject": "Код подтверждения Lalafo Price Insight",
                "text": f"Ваш код подтверждения: {code}\nКод действует 15 минут.",
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            "https://api.resend.com/emails",
            data=payload,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=10):
            pass
