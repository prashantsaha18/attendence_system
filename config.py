import os
from datetime import timedelta
from sqlalchemy.pool import NullPool
from dotenv import load_dotenv

load_dotenv()


class Config:
    SECRET_KEY = os.environ["SECRET_KEY"]
    DEBUG = False
    TESTING = False

    # neon postgres — NullPool is required for serverless (no persistent connections)
    SQLALCHEMY_DATABASE_URI = os.environ["DATABASE_URL"]
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        "poolclass": NullPool,
        "connect_args": {"sslmode": "require"},
    }

    JWT_SECRET_KEY = os.environ["JWT_SECRET_KEY"]
    JWT_ACCESS_TOKEN_EXPIRES  = timedelta(hours=8)
    JWT_REFRESH_TOKEN_EXPIRES = timedelta(days=30)

    MAX_CONTENT_LENGTH = 10 * 1024 * 1024   # 10mb
    ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}

    FACE_RECOGNITION_TOLERANCE  = float(os.getenv("FACE_TOLERANCE", "0.55"))
    ANTI_SPOOF_COOLDOWN_SECONDS = int(os.getenv("ANTI_SPOOF_COOLDOWN", "300"))

    WORK_START_HOUR         = int(os.getenv("WORK_START_HOUR", "9"))
    LATE_THRESHOLD_MINUTES  = int(os.getenv("LATE_THRESHOLD_MINUTES", "15"))

    RATELIMIT_DEFAULT     = "300 per hour"
    RATELIMIT_STORAGE_URL = "memory://"

    ALLOWED_ORIGINS = os.getenv("ALLOWED_ORIGINS", "*")

    @staticmethod
    def init_app(app):
        pass


class DevelopmentConfig(Config):
    DEBUG = True
    SQLALCHEMY_DATABASE_URI = os.getenv("DATABASE_URL", "sqlite:///dev.db")
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}
    SECRET_KEY     = os.getenv("SECRET_KEY", "dev-secret-not-for-production")
    JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "dev-jwt-not-for-production")


class ProductionConfig(Config):
    pass


class TestingConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SQLALCHEMY_ENGINE_OPTIONS = {}
    SECRET_KEY     = "testing"
    JWT_SECRET_KEY = "testing-jwt"
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(seconds=30)


config = {
    "development": DevelopmentConfig,
    "production":  ProductionConfig,
    "testing":     TestingConfig,
    "default":     DevelopmentConfig,
}
