import os
import secrets

from flask import Flask, jsonify, render_template, request, send_from_directory
from flask_wtf.csrf import CSRFProtect

from config import Config

ERROR_MESSAGES = {
    400: (
        "Request rejected",
        "Your form expired or could not be verified. Go back, refresh the page and try again.",
    ),
    403: ("Not allowed", "You do not have permission to open this page."),
    404: ("Page not found", "The page you were looking for does not exist."),
    405: ("Method not allowed", "This address does not accept that kind of request."),
    500: ("Something went wrong", "The server hit an unexpected problem. Please try again."),
}

API_MESSAGES = {
    400: "Bad request.",
    403: "You do not have permission to do this.",
    404: "Not found.",
    405: "This endpoint does not accept that HTTP method.",
    500: "The server hit an unexpected problem.",
}

csrf = CSRFProtect()


def _load_dev_secret_key(database_path):
    """Return a persistent random secret key for local development."""
    path = os.path.join(os.path.dirname(database_path), ".secret_key")
    try:
        with open(path, encoding="utf-8") as handle:
            key = handle.read().strip()
        if key:
            return key
    except FileNotFoundError:
        pass
    key = secrets.token_hex(32)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(key)
    return key


def create_app(config_object=Config, overrides=None):
    app = Flask(__name__)
    app.config.from_object(config_object)
    if overrides:
        app.config.update(overrides)

    os.makedirs(os.path.dirname(app.config["DATABASE"]), exist_ok=True)

    if not app.config.get("SECRET_KEY"):
        if app.config.get("IS_PRODUCTION"):
            raise RuntimeError("SECRET_KEY must be set when TYPETRACK_ENV=production.")
        app.config["SECRET_KEY"] = _load_dev_secret_key(app.config["DATABASE"])

    csrf.init_app(app)
    app.extensions["login_attempts"] = {}

    from . import db

    db.init_app(app)

    from .auth import bp as auth_bp
    from .instructor import bp as instructor_bp
    from .api import bp as api_bp
    from .main import bp as main_bp
    from .pages import bp as pages_bp
    from .race import bp as race_bp
    from .stats import bp as stats_bp

    for blueprint in (auth_bp, main_bp, stats_bp, instructor_bp, race_bp, api_bp, pages_bp):
        app.register_blueprint(blueprint)
    csrf.exempt(api_bp)

    @app.route("/favicon.ico")
    def favicon():
        return send_from_directory(app.static_folder, "favicon.ico", mimetype="image/vnd.microsoft.icon")

    from .typing_logic import key_name, format_duration

    from .pagination import page_url

    app.add_template_filter(key_name, "key")
    app.add_template_filter(format_duration, "clock")
    app.add_template_global(page_url, "page_url")

    @app.context_processor
    def inject_constants():
        return {
            "APP_NAME": app.config["APP_NAME"],
            "LEVELS": app.config["LEVELS"],
            "MIN_ACCURACY": app.config["LEADERBOARD_MIN_ACCURACY"],
            "MIN_CHARS": app.config["LEADERBOARD_MIN_CHARS"],
            "MIN_PASSWORD_LENGTH": app.config["MIN_PASSWORD_LENGTH"],
        }

    def render_error(error):
        code = getattr(error, "code", 500) or 500
        if request.path.startswith("/api/"):
            return jsonify({"error": API_MESSAGES.get(code, "Request failed.")}), code
        title, message = ERROR_MESSAGES.get(code, ERROR_MESSAGES[500])
        return render_template("error.html", code=code, title=title, message=message), code

    for code in ERROR_MESSAGES:
        app.register_error_handler(code, render_error)

    with app.app_context():
        db.ensure_database()

    return app
