from uuid import uuid4

from extensions import db
from models import Product


def tao_san_pham(
    ten=None,
    gia=100000,
    ton_kho=5,
    active=True,
):
    product = Product(
        name=ten or f"San pham {uuid4().hex[:8]}",
        category="Test PostgreSQL",
        price=gia,
        stock=ton_kho,
        active=active,
    )

    db.session.add(product)
    db.session.commit()

    return product.id, product.name


def post_with_csrf(client, url, **data):
    """Gửi POST với CSRF token hợp lệ."""
    client.get("/")

    with client.session_transaction() as session:
        data["csrf"] = session["csrf"]

    return client.post(url, data=data)


def test_home_displays_active_product(pg_client):
    _, name = tao_san_pham(ten="PostgreSQL Active Product")

    response = pg_client.get("/")

    assert response.status_code == 200
    assert name in response.get_data(as_text=True)


def test_search_ignores_ascii_case(pg_client):
    _, name = tao_san_pham(ten="PostgreSQL Cotton Shirt")

    response = pg_client.get(
        "/",
        query_string={"q": "COTTON"},
    )

    assert response.status_code == 200
    assert name in response.get_data(as_text=True)


def test_hidden_product_not_displayed(pg_client):
    _, name = tao_san_pham(
        ten="PostgreSQL Hidden Product",
        active=False,
    )

    response = pg_client.get("/")

    assert response.status_code == 200
    assert name not in response.get_data(as_text=True)


def test_cart_quantity_cannot_exceed_stock(pg_client):
    product_id, _ = tao_san_pham(ton_kho=4)

    response = post_with_csrf(
        pg_client,
        f"/cart/{product_id}",
        qty=10,
        mode="add",
    )

    assert response.status_code == 302

    with pg_client.session_transaction() as session:
        assert session["cart"] == {str(product_id): 4}


def test_cart_add_quantity_and_remove_product(pg_client):
    product_id, _ = tao_san_pham(ton_kho=10)

    # Thêm lần đầu 2 sản phẩm.
    post_with_csrf(
        pg_client,
        f"/cart/{product_id}",
        qty=2,
        mode="add",
    )

    # Thêm tiếp 3 sản phẩm.
    post_with_csrf(
        pg_client,
        f"/cart/{product_id}",
        qty=3,
        mode="add",
    )

    with pg_client.session_transaction() as session:
        assert session["cart"] == {str(product_id): 5}

    # Số lượng bằng 0 thì sản phẩm bị xóa khỏi giỏ.
    post_with_csrf(
        pg_client,
        f"/cart/{product_id}",
        qty=0,
    )

    with pg_client.session_transaction() as session:
        assert str(product_id) not in session.get("cart", {})
