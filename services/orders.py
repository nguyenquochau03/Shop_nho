from extensions import db
from models import Order, OrderItem, Product


def fetch_orders(user_id=None):
    query = db.select(Order).order_by(Order.id.desc())

    if user_id is not None:
        query = query.where(Order.user_id == user_id)

    orders = db.session.scalars(query).all()

    if not orders:
        return []

    order_ids = [order.id for order in orders]

    rows = db.session.execute(
        db.select(OrderItem, Product.name)
        .join(Product, Product.id == OrderItem.product_id)
        .where(OrderItem.order_id.in_(order_ids))
        .order_by(OrderItem.order_id)
    ).all()

    items_by_order = {order_id: [] for order_id in order_ids}

    for item, product_name in rows:
        items_by_order[item.order_id].append(
            {
                "order_id": item.order_id,
                "product_id": item.product_id,
                "qty": item.qty,
                "price": item.price,
                "name": product_name,
            }
        )

    return [
        (order, items_by_order[order.id])
        for order in orders
    ]


def da_nhan_hang(uid, pid):
    order_id = db.session.scalar(
        db.select(Order.id)
        .join(OrderItem, OrderItem.order_id == Order.id)
        .where(
            Order.user_id == uid,
            OrderItem.product_id == pid,
            Order.status == "Hoàn tất",
        )
        .limit(1)
    )

    return order_id is not None
