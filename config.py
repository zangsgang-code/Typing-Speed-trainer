import os

from dotenv import load_dotenv

BASE_DIR = os.path.abspath(os.path.dirname(__file__))

load_dotenv(os.path.join(BASE_DIR, ".env"))


def _flag(name, default):
    value = os.environ.get(name)
    if value is None or value == "":
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")


class Config:
    """Settings for TypeTrack.

    Set TYPETRACK_ENV=production for a real deployment. Production mode requires
    SECRET_KEY and marks the session cookie as Secure.
    """

    APP_NAME = "TypeTrack"

    ENV_NAME = os.environ.get("TYPETRACK_ENV", "development").strip().lower()
    IS_PRODUCTION = ENV_NAME == "production"

    # In development a random key is generated once and stored in instance/.secret_key.
    SECRET_KEY = os.environ.get("SECRET_KEY") or None

    DATABASE = os.environ.get("TYPETRACK_DATABASE") or os.path.join(BASE_DIR, "instance", "typetrack.sqlite")

    # Load the sample users, results and races when the database is empty.
    SEED_SAMPLE_DATA = _flag("TYPETRACK_SEED_SAMPLE", True)
    PUBLIC_URL = os.environ.get("TYPETRACK_PUBLIC_URL", "")
    REPO_URL = os.environ.get("TYPETRACK_REPO_URL", "")
    PIPELINE_OUTPUT_DIR = os.environ.get("TYPETRACK_PIPELINE_OUTPUT") or os.path.join(BASE_DIR, "data", "processed")

    # Sessions and cookies
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = _flag("TYPETRACK_SECURE_COOKIES", IS_PRODUCTION)
    PERMANENT_SESSION_LIFETIME = 12 * 60 * 60
    WTF_CSRF_TIME_LIMIT = 12 * 60 * 60

    # Login throttling (per client address and username)
    LOGIN_MAX_ATTEMPTS = 5
    LOGIN_LOCKOUT_SECONDS = 300
    MIN_PASSWORD_LENGTH = 8

    # Typing rules
    LEVELS = ("beginner", "intermediate", "advanced")
    TEST_DURATIONS = (30, 60, 120)
    TEST_CHARS_PER_SECOND = 12
    LEADERBOARD_MIN_ACCURACY = 80.0
    LEADERBOARD_MIN_CHARS = 50
    MAX_PLAUSIBLE_WPM = 250

    # Lists
    PER_PAGE = 20

    RACE_MAX_PLAYERS = 6
    RACE_COUNTDOWN_SECONDS = 3
    RACE_TIME_LIMIT_SECONDS = 180
    RACE_ROOM_TTL_SECONDS = 6 * 60 * 60
    AI_DIFFICULTIES = ("easy", "normal", "hard")


class TestingConfig(Config):
    TESTING = True
    IS_PRODUCTION = False
    SECRET_KEY = "testing-secret"
    SESSION_COOKIE_SECURE = False
    WTF_CSRF_ENABLED = False
    SEED_SAMPLE_DATA = False
