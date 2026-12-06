import re
import smtplib
import ssl
from dataclasses import dataclass
from email.message import EmailMessage

import requests

MAX_FILE = 10 * 1024 * 1024


class DeliveryError(Exception):
    """A safe message for the sender and delivery journal."""


@dataclass(frozen=True)
class Attachment:
    name: str
    content: bytes


@dataclass(frozen=True)
class Notification:
    channel: str
    recipient: str
    text: str
    subject: str
    attachment: Attachment | None

    @classmethod
    def from_form(cls, form, upload):
        channel = form.get("channel", "")
        recipient = form.get("recipient", "").strip()
        text = form.get("message", "").strip()
        subject = form.get("subject", "").strip()
        if channel not in {"email", "telegram"}:
            raise ValueError("Выберите канал отправки.")
        if not text or len(text) > 4000:
            raise ValueError("Введите от 1 до 4000 символов сообщения.")
        if channel == "email":
            if len(recipient) > 254 or not re.fullmatch(r"[a-zA-Z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)+", recipient):
                raise ValueError("Введите один корректный адрес электронной почты.")
            if not subject or len(subject) > 160 or any(c in subject for c in "\r\n"):
                raise ValueError("Введите тему письма длиной до 160 символов.")
        elif not re.fullmatch(r"-?[1-9][0-9]{0,18}|@[A-Za-z][A-Za-z0-9_]{4,31}", recipient):
            raise ValueError("Укажите числовой chat ID или @имя канала Telegram.")
        attachment = None
        if upload and upload.filename:
            name = upload.filename.replace("\\", "/").rsplit("/", 1)[-1]
            name = "".join(c for c in name if c.isprintable()).strip()[:180]
            if name in {"", ".", ".."}:
                raise ValueError("У файла должно быть корректное имя.")
            content = upload.stream.read(MAX_FILE + 1)
            if len(content) > MAX_FILE:
                raise ValueError("Размер вложения не должен превышать 10 МБ.")
            if not content:
                raise ValueError("Выбранный файл пуст.")
            attachment = Attachment(name, content)
        if channel == "telegram":
            limit = 1024 if attachment else 4096
            if len(text.encode("utf-16-le")) // 2 > limit:
                raise ValueError(f"Допустимая длина сообщения Telegram — {limit} символов для этого типа отправки.")
        return cls(channel, recipient, text, subject, attachment)


def send_email(notification, config):
    if not config["host"] or not config["sender"]:
        raise DeliveryError("Заполните SMTP host и sender в config.toml.")
    protocol = config["security"]
    if protocol not in {"ssl", "starttls"}:
        raise DeliveryError("В параметре SMTP security укажите ssl или starttls.")
    message = EmailMessage()
    message["From"] = config["sender"]
    message["To"] = notification.recipient
    message["Subject"] = notification.subject
    message.set_content(notification.text)
    if notification.attachment:
        file = notification.attachment
        message.add_attachment(file.content, maintype="application", subtype="octet-stream", filename=file.name)
    context = ssl.create_default_context()
    options = {"host": config["host"], "port": config["port"], "timeout": 12}
    try:
        # Keep the send result even if the server disconnects while closing.
        client = smtplib.SMTP_SSL(**options, context=context) if protocol == "ssl" else smtplib.SMTP(**options)
        try:
            if protocol == "starttls":
                client.starttls(context=context)
            if config["username"]:
                client.login(config["username"], config["password"])
            client.send_message(message)
        finally:
            client.close()
    except smtplib.SMTPAuthenticationError as exc:
        raise DeliveryError("SMTP-сервер отклонил учётные данные.") from exc
    except (OSError, ValueError, TypeError) as exc:
        raise DeliveryError("SMTP-сервер не подтвердил приём письма.") from exc


def send_telegram(notification, config):
    token = config["bot_token"].strip()
    if not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", token):
        raise DeliveryError("Укажите токен Telegram-бота в config.toml.")
    fields = {"chat_id": notification.recipient}
    files = None
    if notification.attachment:
        method = "sendDocument"
        fields["caption"] = notification.text
        file = notification.attachment
        files = {"document": (file.name, file.content)}
    else:
        method = "sendMessage"
        fields["text"] = notification.text
    try:
        response = requests.post(
            f"https://api.telegram.org/bot{token}/{method}",
            data=fields, files=files, timeout=(5, 20), allow_redirects=False,
        )
        result = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise DeliveryError("Telegram не подтвердил приём уведомления.") from exc
    if not response.ok or not isinstance(result, dict) or result.get("ok") is not True:
        raise DeliveryError("Telegram отклонил запрос. Проверьте получателя и права бота.")
