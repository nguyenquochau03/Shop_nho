from uuid import uuid4

from sqlalchemy import func, select

from extensions import db
from models import Order, OrderItem, Product, User

GIAO_HANG = {
    "name": "Nguyen Van A",
    "phone": "0900000000",
    "address": "Tay Ninh",
}


def post_with_csrf(client, url, **data):
    client.get("/")
    with client.session_transaction() as session:
        data["csrf"] = session["csrf"]
    return client.post(url, data=data)


def tao_san_pham(ton_kho=5, gia=100000):
    product = Product(
        name=f"San pham {uuid4().hex[:8]}",
        category="Test PostgreSQL",
        price=gia,
        stock=ton_kho,
        active=True,
    )
    db.session.add(product)
    db.session.commit()
    return product.id


def dang_ky(client):
    email = f"{uuid4().hex}@example.com"
    response = post_with_csrf(
        client,
        "/register",
        email=email,
        password="matkhau123",
    )
    assert response.status_code == 302


def dat_hang(client, product_id, qty=2):
    post_with_csrf(
        client,
        f"/cart/{product_id}",
        qty=qty,
        mode="add",
    )
    return post_with_csrf(client, "/checkout", **GIAO_HANG)


def test_checkout_thanh_cong_va_tru_ton_kho(pg_client):
    dang_ky(pg_client)
    product_id = tao_san_pham(ton_kho=5, gia=100000)

    response = dat_hang(pg_client, product_id, qty=2)

    assert response.status_code == 302

    order = db.session.scalar(select(Order))
    assert order is not None
    assert order.total == 200000
    assert order.status == "Chờ xử lý"

    item = db.session.scalar(select(OrderItem).where(OrderItem.order_id == order.id))
    assert item is not None
    assert item.product_id == product_id
    assert item.qty == 2
    assert item.price == 100000

    product = db.session.get(Product, product_id)
    assert product.stock == 3

    with pg_client.session_transaction() as session:
        assert "cart" not in session


def test_checkout_thieu_hang_rollback_toan_bo_don(pg_client):
    dang_ky(pg_client)

    product_a = tao_san_pham(ton_kho=5)
    product_b = tao_san_pham(ton_kho=1)

    # Giả lập giỏ hàng cũ: tồn kho đã thay đổi sau khi thêm vào giỏ.
    with pg_client.session_transaction() as session:
        session["cart"] = {
            str(product_a): 1,
            str(product_b): 2,
        }

    response = post_with_csrf(pg_client, "/checkout", **GIAO_HANG)

    assert response.status_code == 302
    assert db.session.scalar(select(func.count(Order.id))) == 0
    assert db.session.scalar(select(func.count(OrderItem.order_id))) == 0

    assert db.session.get(Product, product_a).stock == 5
    assert db.session.get(Product, product_b).stock == 1


def test_chu_don_huy_don_va_duoc_hoan_ton_kho(pg_client):
    dang_ky(pg_client)
    product_id = tao_san_pham(ton_kho=5)

    dat_hang(pg_client, product_id, qty=2)

    order = db.session.scalar(select(Order))
    assert order is not None
    order_id = order.id

    assert db.session.get(Product, product_id).stock == 3

    response = post_with_csrf(
        pg_client,
        f"/orders/{order_id}/cancel",
    )

    assert response.status_code == 302
    assert db.session.get(Order, order_id).status == "Đã hủy"
    assert db.session.get(Product, product_id).stock == 5


def test_nguoi_khac_khong_the_huy_don(pg_client):
    dang_ky(pg_client)
    product_id = tao_san_pham(ton_kho=5)

    dat_hang(pg_client, product_id, qty=2)

    order = db.session.scalar(select(Order))
    assert order is not None
    order_id = order.id

    stranger = User(
        email=f"{uuid4().hex}@example.com",
        password="password-hash-placeholder",
        is_admin=False,
    )
    db.session.add(stranger)
    db.session.commit()

    # Chuyển phiên đăng nhập sang một tài khoản khác.
    with pg_client.session_transaction() as session:
        session["uid"] = stranger.id

    response = post_with_csrf(
        pg_client,
        f"/orders/{order_id}/cancel",
    )

    assert response.status_code == 302
    assert db.session.get(Order, order_id).status == "Chờ xử lý"
    assert db.session.get(Product, product_id).stock == 3
