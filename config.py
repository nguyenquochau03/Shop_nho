import os
import secrets

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY") or secrets.token_hex(32)

    SQLALCHEMY_DATABASE_URI = os.environ.get("DATABASE_URL")
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
    MAX_CONTENT_LENGTH = 2 * 1024 * 1024

    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_HTTPONLY = True


class DevelopmentConfig(Config):
    DEBUG = True


class ProductionConfig(Config):
    DEBUG = False
    TESTING = False

    SESSION_COOKIE_SECURE = True


class TestingConfig(Config):
    TESTING = True
    DEBUG = False

    SQLALCHEMY_DATABASE_URI = os.environ.get("TEST_DATABASE_URL")


def get_config():
    env = os.environ.get("FLASK_ENV", "development").lower()

    configs = {
        "development": DevelopmentConfig,
        "testing": TestingConfig,
        "production": ProductionConfig,
    }

    if env not in configs:
        raise RuntimeError(
            f"FLASK_ENV không hợp lệ: {env}. Chỉ chấp nhận development, testing hoặc production."
        )

    config = configs[env]

    if config is ProductionConfig and not os.environ.get("SECRET_KEY"):
        raise RuntimeError("Production yêu cầu cấu hình SECRET_KEY.")

    if not config.SQLALCHEMY_DATABASE_URI:
        variable = "TEST_DATABASE_URL" if config is TestingConfig else "DATABASE_URL"
        raise RuntimeError(f"Chưa cấu hình {variable} trong môi trường hiện tại.")

    return config
