import asyncio
import smtplib
from email.mime.text import MIMEText

from .config import Settings


class Notifier:
    def __init__(self, settings: Settings):
        self._settings = settings

    async def send(self, subject: str, body: str) -> None:
        await asyncio.to_thread(self._send_sync, subject, body)

    def _send_sync(self, subject: str, body: str) -> None:
        s = self._settings
        msg = MIMEText(body, "plain", "utf-8")
        msg["Subject"] = f"[NIBE S325] {subject}"
        msg["From"] = s.mail_from
        msg["To"] = s.mail_to

        with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=15) as server:
            if s.smtp_use_starttls:
                server.starttls()
            if s.smtp_username:
                server.login(s.smtp_username, s.smtp_password)
            server.sendmail(s.mail_from, [s.mail_to], msg.as_string())
