from flask import session

from extensions import db
from models import Product


def cart_items():
    items = []

    for pid, qty in session.get("cart", {}).items():
        product = db.session.scalar(
            db.select(Product).where(
                Product.id == int(pid),
                Product.active.is_(True),
            )
        )

        if product:
            items.append((product, qty))

    total = sum(product.price * qty for product, qty in items)

    return items, total
