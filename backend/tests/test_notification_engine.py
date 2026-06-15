import unittest
from unittest.mock import MagicMock, patch
from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from app.notification_engine import NotificationEngine


ALERT = {
    "order_id": "EL-TEST",
    "severity": "HIGH",
    "message": "Predicted breach.",
    "reason": "Test reason.",
    "recommended_action": "Test action.",
}


class NotificationEngineTest(unittest.TestCase):
    def test_unconfigured_email_is_reported_honestly(self) -> None:
        engine = NotificationEngine()
        engine.smtp_host = ""

        result = engine.send_alert(ALERT)

        self.assertEqual(result["delivery_status"], "NOT_CONFIGURED")
        self.assertFalse(engine.health()["configured"])

    def test_smtp_success_and_failure_are_reported(self) -> None:
        engine = NotificationEngine()
        engine.smtp_host = "smtp.test"
        engine.smtp_username = "user"
        engine.smtp_password = "password"
        engine.alert_from = "from@test"
        engine.alert_to = "to@test"

        smtp = MagicMock()
        smtp.__enter__.return_value = smtp
        with patch("app.notification_engine.smtplib.SMTP", return_value=smtp):
            success = engine.send_alert(ALERT)

        self.assertEqual(success["delivery_status"], "SENT")
        smtp.send_message.assert_called_once()
        self.assertEqual(engine.health()["to"], "to**@test")

        with patch(
            "app.notification_engine.smtplib.SMTP",
            side_effect=OSError("network unavailable"),
        ):
            failure = engine.send_alert(ALERT)

        self.assertEqual(failure["delivery_status"], "FAILED")

    def test_ssl_delivery_uses_smtp_ssl(self) -> None:
        engine = NotificationEngine()
        engine.smtp_host = "smtp.test"
        engine.smtp_port = 465
        engine.smtp_security = "ssl"
        engine.smtp_username = "user"
        engine.smtp_password = "password"
        engine.alert_from = "from@test"
        engine.alert_to = "to@test"

        smtp = MagicMock()
        smtp.__enter__.return_value = smtp
        with patch(
            "app.notification_engine.smtplib.SMTP_SSL",
            return_value=smtp,
        ):
            result = engine.send_test_email()

        self.assertEqual(result["delivery_status"], "SENT")
        smtp.starttls.assert_not_called()
        smtp.send_message.assert_called_once()


if __name__ == "__main__":
    unittest.main()
