"""Small notification adapter interface with an explicit local dry-run default."""
import smtplib
from email.message import EmailMessage
import requests
from .settings import settings


class ConsoleNotifier:
    channel = "console"

    def send(self, recipient: str, subject: str, message: str) -> str:
        print(f"[HEATSHIELD DRY RUN] Delivery suppressed\n{subject}\n{message}")
        return "dry-run-console"


class SMTPNotifier:
    channel = "email"

    def send(self, recipient: str, subject: str, message: str) -> str:
        email = EmailMessage()
        email["Subject"] = subject
        email["From"] = settings.smtp_from
        email["To"] = recipient
        email.set_content(message)
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
            smtp.starttls()
            smtp.login(settings.smtp_username, settings.smtp_password)
            smtp.send_message(email)
        return "sent"


class TelegramNotifier:
    channel = "telegram"

    def send(self, recipient: str, subject: str, message: str) -> str:
        response = requests.post(
            f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage",
            json={"chat_id": recipient, "text": f"{subject}\n\n{message}"}, timeout=10)
        response.raise_for_status()
        return "sent"


def notifier_for(contact_type: str):
    if contact_type == "email" and all((settings.smtp_host, settings.smtp_from,
                                         settings.smtp_username, settings.smtp_password)):
        return SMTPNotifier()
    if contact_type == "telegram" and settings.telegram_bot_token:
        return TelegramNotifier()
    return ConsoleNotifier()
