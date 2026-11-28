import os

from flask import Flask, render_template

from config import Config

ERROR_MESSAGES = {
    403: ("Not allowed", "You do not have permission to open this page."),
    404: ("Page not found", "The page you were looking for does not exist."),
}


def create_app(config_object=Config, overrides=None):
    app = Flask(__name__)
    app.config.from_object(config_object)
    if overrides:
        app.config.update(overrides)

    os.makedirs(os.path.dirname(app.config["DATABASE"]), exist_ok=True)

    from . import db

    db.init_app(app)

    from .auth import bp as auth_bp
    from .instructor import bp as instructor_bp
    from .main import bp as main_bp
    from .stats import bp as stats_bp

    for blueprint in (auth_bp, main_bp, stats_bp, instructor_bp):
        app.register_blueprint(blueprint)

    from .typing_logic import key_name

    app.add_template_filter(key_name, "key")

    @app.context_processor
    def inject_constants():
        return {
            "APP_NAME": app.config["APP_NAME"],
            "LEVELS": app.config["LEVELS"],
            "MIN_ACCURACY": app.config["LEADERBOARD_MIN_ACCURACY"],
        }

    def render_error(error):
        title, message = ERROR_MESSAGES[error.code]
        return render_template("error.html", code=error.code, title=title, message=message), error.code

    for code in ERROR_MESSAGES:
        app.register_error_handler(code, render_error)

    with app.app_context():
        db.ensure_database()

    return app
