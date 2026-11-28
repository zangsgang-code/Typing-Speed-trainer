import os

BASE_DIR = os.path.abspath(os.path.dirname(__file__))


class Config:
    APP_NAME = "TypeTrack"
    SECRET_KEY = os.environ.get("SECRET_KEY", "change-this-secret-key")
    DATABASE = os.environ.get(
        "TYPETRACK_DATABASE", os.path.join(BASE_DIR, "instance", "typetrack.sqlite")
    )
    SEED_DEMO = True
    LEVELS = ("beginner", "intermediate", "advanced")
    TEST_DURATIONS = (30, 60, 120)
    TEST_CHARS_PER_SECOND = 12
    LEADERBOARD_MIN_ACCURACY = 80.0
    MAX_PLAUSIBLE_WPM = 250


class TestingConfig(Config):
    TESTING = True
    SECRET_KEY = "testing-secret"
