import os
import secrets

from flask import Flask, render_template, send_from_directory
from flask_wtf.csrf import CSRFProtect

from config import Config

ERROR_MESSAGES = {
    400: (
        "Request rejected",
        "Your form expired or could not be verified. Go back, refresh the page and try again.",
    ),
    403: ("Not allowed", "You do not have permission to open this page."),
    404: ("Page not found", "The page you were looking for does not exist."),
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
    from .main import bp as main_bp
    from .race import bp as race_bp
    from .stats import bp as stats_bp

    for blueprint in (auth_bp, main_bp, stats_bp, instructor_bp, race_bp):
        app.register_blueprint(blueprint)

    @app.route("/favicon.ico")
    def favicon():
        return send_from_directory(app.static_folder, "favicon.ico", mimetype="image/vnd.microsoft.icon")

    from .typing_logic import key_name

    from .pagination import page_url

    app.add_template_filter(key_name, "key")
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
        title, message = ERROR_MESSAGES[error.code]
        return render_template("error.html", code=error.code, title=title, message=message), error.code

    for code in ERROR_MESSAGES:
        app.register_error_handler(code, render_error)

    with app.app_context():
        db.ensure_database()

    return app
