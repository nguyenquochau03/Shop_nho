import pytest

import app as shop
from config import TestingConfig


@pytest.fixture
def app(tmp_path):
    db_path = tmp_path / "test.db"
    upload_path = tmp_path / "uploads"

    app = shop.create_app(
        config_class=TestingConfig,
        test_config={
            "DATABASE": db_path,
            "UPLOAD_DIR": upload_path,
        },
    )

    app_context = app.app_context()
    app_context.push()

    shop.init_db()

    yield app

    app_context.pop()


@pytest.fixture
def client(app):
    return app.test_client()
