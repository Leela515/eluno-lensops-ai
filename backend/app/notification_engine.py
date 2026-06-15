import os
import smtplib
from email.message import EmailMessage


class NotificationEngine:
    def __init__(self) -> None:
        self.smtp_host = os.getenv("SMTP_HOST", "")
        self.smtp_port = int(os.getenv("SMTP_PORT", "587"))
        self.smtp_username = os.getenv("SMTP_USERNAME", "")
        self.smtp_password = os.getenv("SMTP_PASSWORD", "")
        self.smtp_security = os.getenv(
            "SMTP_SECURITY",
            "starttls",
        ).strip().lower()
        self.alert_from = os.getenv("ALERT_FROM_EMAIL", self.smtp_username)
        self.alert_to = os.getenv("ALERT_TO_EMAIL", "")

    @property
    def configured(self) -> bool:
        return bool(
            self.smtp_host
            and self.smtp_username
            and self.smtp_password
            and self.alert_from
            and self.alert_to
            and self.smtp_security in {"starttls", "ssl", "plain"}
        )

    def health(self) -> dict:
        return {
            "configured": self.configured,
            "channel": "EMAIL",
            "smtp_host": self.smtp_host if self.smtp_host else None,
            "smtp_port": self.smtp_port,
            "security": self.smtp_security,
            "from": self._mask_email(self.alert_from),
            "to": self._mask_email(self.alert_to),
        }

    def send_test_email(self) -> dict:
        return self.send_alert(
            {
                "order_id": "INTEGRATION-TEST",
                "severity": "TEST",
                "message": (
                    "Eluno LensOps email integration is configured correctly."
                ),
                "reason": "Manual integration verification.",
                "recommended_action": (
                    "No action required. This is a test notification."
                ),
            }
        )

    def send_alert(self, alert: dict) -> dict:
        if not self.configured:
            return {
                "channel": "EMAIL",
                "delivery_status": "NOT_CONFIGURED",
            }

        message = EmailMessage()
        message["Subject"] = (
            f"[{alert['severity']}] SLA alert for {alert['order_id']}"
        )
        message["From"] = self.alert_from
        message["To"] = self.alert_to
        message.set_content(
            "\n".join(
                [
                    alert["message"],
                    f"Reason: {alert['reason']}",
                    f"Recommended action: {alert['recommended_action']}",
                ]
            )
        )

        try:
            smtp_class = (
                smtplib.SMTP_SSL
                if self.smtp_security == "ssl"
                else smtplib.SMTP
            )
            with smtp_class(
                self.smtp_host,
                self.smtp_port,
                timeout=15,
            ) as server:
                if self.smtp_security == "starttls":
                    server.starttls()
                server.login(self.smtp_username, self.smtp_password)
                server.send_message(message)
        except (OSError, smtplib.SMTPException) as error:
            return {
                "channel": "EMAIL",
                "delivery_status": "FAILED",
                "delivery_error": str(error),
            }

        return {
            "channel": "EMAIL",
            "delivery_status": "SENT",
        }

    @staticmethod
    def _mask_email(value: str) -> str | None:
        if not value or "@" not in value:
            return None
        local, domain = value.split("@", 1)
        visible = local[:2]
        return f"{visible}{'*' * max(2, len(local) - 2)}@{domain}"
