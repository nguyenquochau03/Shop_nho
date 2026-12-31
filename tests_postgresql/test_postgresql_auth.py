import uuid

from sqlalchemy import select
from werkzeug.security import check_password_hash

from extensions import db
from models import User

MAT_KHAU = "matkhau123"


def post_with_csrf(client, url, **data):
    """Gửi POST với CSRF token hợp lệ."""
    client.get("/")

    with client.session_transaction() as session:
        data["csrf"] = session["csrf"]

    return client.post(url, data=data)


def email_test():
    return f"{uuid.uuid4().hex}@example.com"


def test_register_success(pg_client):
    email = email_test()

    response = post_with_csrf(
        pg_client,
        "/register",
        email=email,
        password=MAT_KHAU,
    )

    assert response.status_code == 302

    user = db.session.scalar(select(User).where(User.email == email))

    assert user is not None
    assert user.email == email
    assert check_password_hash(user.password, MAT_KHAU)


def test_register_duplicate_email(pg_client):
    email = email_test()

    post_with_csrf(
        pg_client,
        "/register",
        email=email,
        password=MAT_KHAU,
    )

    response = post_with_csrf(
        pg_client,
        "/register",
        email=email,
        password=MAT_KHAU,
    )

    assert response.status_code == 302

    users = db.session.scalars(select(User).where(User.email == email)).all()

    assert len(users) == 1


def test_register_password_too_short(pg_client):
    email = email_test()

    response = post_with_csrf(
        pg_client,
        "/register",
        email=email,
        password="123",
    )

    assert response.status_code == 302

    user = db.session.scalar(select(User).where(User.email == email))

    assert user is None


def test_login_success_and_failure(pg_client):
    email = email_test()

    # Tạo tài khoản.
    post_with_csrf(
        pg_client,
        "/register",
        email=email,
        password=MAT_KHAU,
    )

    # Đăng xuất.
    post_with_csrf(pg_client, "/logout")

    # Đăng nhập sai mật khẩu.
    response = post_with_csrf(
        pg_client,
        "/login",
        email=email,
        password="sai-mat-khau",
    )

    assert response.status_code == 200

    with pg_client.session_transaction() as session:
        assert "uid" not in session

    # Đăng nhập đúng.
    response = post_with_csrf(
        pg_client,
        "/login",
        email=email,
        password=MAT_KHAU,
    )

    assert response.status_code == 302

    with pg_client.session_transaction() as session:
        assert "uid" in session


def test_guest_cannot_access_orders(pg_client):
    response = pg_client.get("/orders")

    assert response.status_code == 302
    assert "/login" in response.headers["Location"]
