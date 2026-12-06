import io
import re
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from app import create_app
from delivery import MAX_FILE
from settings import read_config


class ApplicationTest(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.config = deepcopy(read_config())
        self.path = Path(folder.name) / "attempts.jsonl"
        self.config["app"]["log_file"] = self.path
        self.config["app"]["demo"] = False
        self.config["smtp"].update(host="smtp.example.test", sender="sender@example.test")
        self.config["telegram"]["bot_token"] = "1234:test_token"
        self.client = create_app(self.config).test_client()
        html = self.client.get("/").get_data(as_text=True)
        self.headers = {"X-CSRF-Token": re.search(r'name="csrf-token" content="([^"]+)', html)[1]}

    def send(self, **fields):
        data = {"channel": "email", "recipient": "student@example.test",
                "subject": "Практическая работа", "message": "Текст уведомления"}
        data.update(fields)
        return self.client.post("/api/send", headers=self.headers, data=data)

    def history(self):
        return self.client.get("/api/journal").get_json()["items"]

    @patch("delivery.smtplib.SMTP_SSL")
    def test_smtp_mime_attachment_and_journal(self, smtp):
        response = self.send(attachment=(io.BytesIO(b"sample"), "пример.txt"))
        self.assertEqual(response.status_code, 200)
        mail = smtp.return_value.send_message.call_args.args[0]
        self.assertEqual(mail["To"], "student@example.test")
        self.assertEqual(next(mail.iter_attachments()).get_payload(decode=True), b"sample")
        self.assertEqual(self.history()[0]["status"], "sent")

    @patch("delivery.requests.post")
    def test_telegram_text_and_document(self, post):
        post.return_value.ok = True
        post.return_value.json.return_value = {"ok": True}
        for payload, method in [({}, "sendMessage"),
                                ({"attachment": (io.BytesIO(b"data"), "example.txt")}, "sendDocument")]:
            result = self.send(channel="telegram", recipient="-1234", **payload)
            self.assertEqual(result.status_code, 200)
            self.assertTrue(post.call_args.args[0].endswith("/" + method))
        self.assertEqual(post.call_args.kwargs["files"]["document"], ("example.txt", b"data"))
        self.assertEqual(len(self.history()), 2)

    @patch("delivery.requests.post")
    def test_provider_rejection_is_logged(self, post):
        post.return_value.ok = False
        post.return_value.json.return_value = {"ok": False}
        response = self.send(channel="telegram", recipient="1234")
        self.assertEqual(response.status_code, 502)
        self.assertEqual(self.history()[0]["status"], "error")
        self.assertNotIn("test_token", self.path.read_text(encoding="utf-8"))

    @patch("delivery.smtplib.SMTP_SSL")
    def test_demo_records_without_transport(self, smtp):
        self.config["app"]["demo"] = True
        self.assertEqual(self.send().get_json()["status"], "demo")
        self.assertEqual(self.history()[0]["status"], "demo")
        smtp.assert_not_called()

    def test_validation_and_form_token(self):
        self.assertEqual(self.send(recipient="invalid").status_code, 400)
        self.assertEqual(self.send(subject="").status_code, 400)
        self.assertEqual(self.send(attachment=(io.BytesIO(b"x" * (MAX_FILE + 1)), "large.bin")).status_code, 400)
        self.assertEqual(self.client.post("/api/send").status_code, 403)
        self.assertEqual(self.history(), [])
