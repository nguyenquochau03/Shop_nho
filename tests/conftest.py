import os

import pytest
from sqlalchemy import text
from sqlalchemy.engine import make_url

from app import create_app
from commands import them_san_pham_mau
from config import TestingConfig
from extensions import db


def xoa_du_lieu():
    db.session.remove()
    with db.engine.begin() as conn:
        conn.execute(
            text(
                "TRUNCATE TABLE users, products, orders, order_items, coupons, reviews "
                "RESTART IDENTITY CASCADE"
            )
        )


@pytest.fixture
def app(tmp_path):
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Chua cau hinh TEST_DATABASE_URL")
    u = make_url(url)
    # Chốt an toàn: fixture này xóa sạch dữ liệu nên chỉ được chạy trên database test
    if u.drivername != "postgresql+psycopg" or u.database != "cho_nho_test":
        pytest.fail("Chi duoc phep chay test tren PostgreSQL cho_nho_test")

    app = create_app(
        config_class=TestingConfig,
        test_config={
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": url,
            "UPLOAD_DIR": tmp_path / "uploads",
        },
    )
    with app.app_context():
        db.create_all()
        xoa_du_lieu()
        them_san_pham_mau()
        db.session.remove()
        try:
            yield app
        finally:
            xoa_du_lieu()


@pytest.fixture
def client(app):
    return app.test_client()
