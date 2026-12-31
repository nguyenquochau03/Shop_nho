import os
from uuid import uuid4

import pytest
from sqlalchemy import insert, select
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import create_app
from config import TestingConfig
from extensions import db
from models import Coupon, Order, OrderItem, Product, Review, User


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

    return app


@pytest.fixture
def pg_session(pg_app):
    with pg_app.app_context():
        connection = db.engine.connect()
        transaction = connection.begin()
        session = Session(bind=connection)

        try:
            yield session
        finally:
            session.close()

            if transaction.is_active:
                transaction.rollback()

            connection.close()


def test_create_and_read_relationships(pg_session):
    suffix = uuid4().hex

    user = User(
        email=f"{suffix}@example.com",
        password="hashed-password",
    )

    product = Product(
        name="San pham PostgreSQL",
        category="Test",
        price=150000,
        stock=20,
    )

    pg_session.add_all([user, product])
    pg_session.flush()

    order = Order(
        user=user,
        name="Khach hang test",
        phone="0900000000",
        address="Dia chi kiem thu",
        total=300000,
    )

    order_item = OrderItem(
        order=order,
        product=product,
        qty=2,
        price=150000,
    )

    review = Review(
        user=user,
        product=product,
        rating=5,
        comment="Danh gia kiem thu",
    )

    pg_session.add_all([order, order_item, review])
    pg_session.commit()

    loaded_order = pg_session.get(Order, order.id)

    assert loaded_order.user.email == user.email
    assert loaded_order.items[0].product.name == product.name
    assert loaded_order.items[0].qty == 2

    loaded_review = pg_session.scalar(select(Review).where(Review.user_id == user.id))

    assert loaded_review.product.id == product.id
    assert loaded_review.rating == 5


def test_order_item_composite_primary_key(pg_session):
    suffix = uuid4().hex

    user = User(
        email=f"{suffix}@example.com",
        password="hashed-password",
    )

    product = Product(
        name="San pham khoa kep",
        category="Test",
        price=100000,
        stock=10,
    )

    pg_session.add_all([user, product])
    pg_session.flush()

    order = Order(
        user=user,
        name="Khach test",
        phone="0900000000",
        address="Dia chi test",
        total=200000,
    )

    pg_session.add(order)
    pg_session.flush()

    item = OrderItem(
        order_id=order.id,
        product_id=product.id,
        qty=2,
        price=100000,
    )

    pg_session.add(item)
    pg_session.commit()

    with pytest.raises(IntegrityError):
        pg_session.execute(
            insert(OrderItem).values(
                order_id=order.id,
                product_id=product.id,
                qty=1,
                price=100000,
            )
        )

    pg_session.rollback()


def test_review_unique_constraint(pg_session):
    suffix = uuid4().hex

    user = User(
        email=f"{suffix}@example.com",
        password="hashed-password",
    )

    product = Product(
        name="San pham review",
        category="Test",
        price=50000,
        stock=5,
    )

    pg_session.add_all([user, product])
    pg_session.flush()

    pg_session.add(Review(user=user, product=product, rating=5))
    pg_session.commit()

    pg_session.add(Review(user=user, product=product, rating=4))

    with pytest.raises(IntegrityError):
        pg_session.commit()

    pg_session.rollback()


def test_database_check_constraints(pg_session):
    product = Product(
        name="San pham gia am",
        category="Test",
        price=-100,
        stock=5,
    )

    pg_session.add(product)

    with pytest.raises(IntegrityError):
        pg_session.commit()

    pg_session.rollback()

    coupon = Coupon(
        code=f"BAD{uuid4().hex[:8]}",
        kind="percent",
        value=150,
        min_total=0,
        used=0,
        active=True,
    )

    pg_session.add(coupon)

    with pytest.raises(IntegrityError):
        pg_session.commit()

    pg_session.rollback()
