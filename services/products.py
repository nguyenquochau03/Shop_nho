from flask import abort

from extensions import db
from models import Product


def get_product(pid):
    product = db.session.scalar(
        db.select(Product).where(
            Product.id == pid,
            Product.active.is_(True),
        )
    )

    return product or abort(404)
