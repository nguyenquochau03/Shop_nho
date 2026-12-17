import pytest

import app as shop


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(shop, "DB", tmp_path / "test.db")
    monkeypatch.setattr(shop, "UPLOAD_DIR", tmp_path / "uploads", raising=False)
    shop.init_db()
    shop.app.config.update(TESTING=True)
    return shop.app.test_client()
