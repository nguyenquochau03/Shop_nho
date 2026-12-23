from database import db


def fetch_orders(where="", args=()):
    rows = (
        db()
        .execute(
            f"SELECT * FROM orders {where} ORDER BY id DESC",
            args,
        )
        .fetchall()
    )

    return [
        (
            o,
            db()
            .execute(
                """
                SELECT i.*, p.name
                FROM order_items i
                JOIN products p ON p.id = i.product_id
                WHERE order_id = ?
                """,
                (o["id"],),
            )
            .fetchall(),
        )
        for o in rows
    ]


def da_nhan_hang(uid, pid):
    return (
        db()
        .execute(
            """
            SELECT 1
            FROM orders o
            JOIN order_items i ON i.order_id = o.id
            WHERE o.user_id = ?
              AND i.product_id = ?
              AND o.status = 'Hoàn tất'
            LIMIT 1
            """,
            (uid, pid),
        )
        .fetchone()
        is not None
    )
