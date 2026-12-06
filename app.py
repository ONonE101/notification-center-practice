import secrets

from flask import Flask, jsonify, render_template, request, session

from delivery import DeliveryError, MAX_FILE, Notification, send_email, send_telegram
from journal import Journal
from settings import read_config


def create_app(config=None):
    config = read_config() if config is None else config
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=secrets.token_hex(32),
        MAX_CONTENT_LENGTH=MAX_FILE + 64 * 1024,
        SESSION_COOKIE_SAMESITE="Strict",
        TRUSTED_HOSTS=["127.0.0.1", "localhost"],
    )
    journal = Journal(config["app"]["log_file"])

    @app.get("/")
    def index():
        if "csrf" not in session:
            session["csrf"] = secrets.token_urlsafe(32)
        return render_template("index.html", demo=config["app"]["demo"], csrf=session["csrf"])

    @app.get("/api/journal")
    def history():
        try:
            return jsonify(items=journal.recent())
        except OSError:
            return jsonify(message="Журнал временно недоступен."), 503

    @app.errorhandler(413)
    def too_large(_error):
        return jsonify(message="Размер вложения не должен превышать 10 МБ."), 413

    @app.post("/api/send")
    def send():
        expected = session.get("csrf")
        if not expected or not secrets.compare_digest(expected, request.headers.get("X-CSRF-Token", "")):
            return jsonify(message="Обновите страницу и повторите отправку."), 403
        try:
            notification = Notification.from_form(request.form, request.files.get("attachment"))
        except ValueError as exc:
            return jsonify(message=str(exc)), 400

        status, code = "sent", 200
        if config["app"]["demo"]:
            status = "demo"
            detail = "Демонстрационная отправка записана в журнал."
        else:
            try:
                if notification.channel == "email":
                    send_email(notification, config["smtp"])
                    detail = "SMTP-сервер принял письмо."
                else:
                    send_telegram(notification, config["telegram"])
                    detail = "Telegram принял уведомление."
            except DeliveryError as exc:
                status, code, detail = "error", 502, str(exc)
        try:
            journal.add(notification, status, detail)
        except OSError:
            app.logger.error("Could not write the delivery journal")
            detail += " Запись в журнал недоступна."
        return jsonify(status=status, message=detail), code

    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=8000)
