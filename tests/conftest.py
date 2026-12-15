import pytest

import app as shop


@pytest.fixture
def client(tmp_path, monkeypatch):
    """Mỗi test dùng một database tạm, không đụng tới shop.db thật."""
    monkeypatch.setattr(shop, "DB", tmp_path / "test.db")
    shop.init_db()  # tạo bảng và dữ liệu mẫu trong database tạm
    shop.app.config.update(TESTING=True)
    return shop.app.test_client()
