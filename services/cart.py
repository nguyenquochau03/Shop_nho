from flask import session

from database import db


def cart_items():
    items = []

    for pid, qty in session.get("cart", {}).items():
        p = (
            db()
            .execute(
                "SELECT * FROM products WHERE id=? AND active=1",
                (pid,),
            )
            .fetchone()
        )

        if p:
            items.append((p, qty))

    return items, sum(p["price"] * qty for p, qty in items)
