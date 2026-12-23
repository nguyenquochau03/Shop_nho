from flask import abort

from database import db


def get_product(pid):
    row = (
        db()
        .execute(
            "SELECT * FROM products WHERE id=? AND active=1",
            (pid,),
        )
        .fetchone()
    )
    return row or abort(404)
