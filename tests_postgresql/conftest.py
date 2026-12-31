import os

import pytest
from sqlalchemy import text
from sqlalchemy.engine import make_url

from app import create_app
from config import TestingConfig
from extensions import db


@pytest.fixture(scope="session")
def pg_app():
    database_url = os.environ.get("TEST_DATABASE_URL")

    if not database_url:
        pytest.skip("Chua cau hinh TEST_DATABASE_URL")

    url = make_url(database_url)

    if url.drivername != "postgresql+psycopg" or url.database != "cho_nho_test":
        pytest.fail("Chi duoc phep chay test tren PostgreSQL cho_nho_test")

    app = create_app(
        config_class=TestingConfig,
        test_config={
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": database_url,
        },
    )

    with app.app_context():
        db.create_all()

    return app


@pytest.fixture
def pg_client(pg_app):
    def clear_database():
        db.session.remove()

        with db.engine.begin() as connection:
            connection.execute(
                text(
                    """
                    TRUNCATE TABLE
                        users,
                        products,
                        orders,
                        order_items,
                        coupons,
                        reviews
                    RESTART IDENTITY CASCADE
                    """
                )
            )

    with pg_app.app_context():
        clear_database()

        try:
            yield pg_app.test_client()
        finally:
            clear_database()
