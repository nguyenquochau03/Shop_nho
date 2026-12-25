from datetime import date, timedelta

from sqlalchemy import func

from extensions import db
from models import Order, OrderItem, Product


def thong_ke(conn_or_days, so_ngay=None):
    if so_ngay is None:
        so_ngay = conn_or_days

    hom_nay = date.today()
    ngay_bat_dau = hom_nay - timedelta(days=so_ngay - 1)

    ngay_don_hang = func.date(Order.created)

    dieu_kien = (
        Order.status != "Đã hủy",
        ngay_don_hang.between(
            ngay_bat_dau.isoformat(),
            hom_nay.isoformat(),
        ),
    )

    tong = db.session.execute(
        db.select(
            func.coalesce(func.sum(Order.total), 0).label("doanh_thu"),
            func.count(Order.id).label("so_don"),
            func.coalesce(func.sum(Order.discount), 0).label("giam_gia"),
        ).where(*dieu_kien)
    ).one()

    doanh_thu = tong.doanh_thu
    so_don = tong.so_don
    giam_gia = tong.giam_gia
    trung_binh = doanh_thu // so_don if so_don else 0

    rows = db.session.execute(
        db.select(
            ngay_don_hang.label("ngay"),
            func.coalesce(func.sum(Order.total), 0).label("doanh_thu"),
            func.count(Order.id).label("so_don"),
        )
        .where(*dieu_kien)
        .group_by(ngay_don_hang)
    ).all()

    du_lieu_ngay = {
        row.ngay: (row.doanh_thu, row.so_don)
        for row in rows
    }

    theo_ngay = []

    for i in range(so_ngay - 1, -1, -1):
        ngay_iso = (hom_nay - timedelta(days=i)).isoformat()
        doanh_thu_ngay, so_don_ngay = du_lieu_ngay.get(
            ngay_iso,
            (0, 0),
        )
        theo_ngay.append(
            (ngay_iso, doanh_thu_ngay, so_don_ngay)
        )

    ban_chay = db.session.execute(
        db.select(
            Product.name.label("ten"),
            func.sum(OrderItem.qty).label("so_luong"),
            func.sum(
                OrderItem.qty * OrderItem.price
            ).label("doanh_thu_san_pham"),
        )
        .join(Order, Order.id == OrderItem.order_id)
        .join(Product, Product.id == OrderItem.product_id)
        .where(
            Order.status != "Đã hủy",
            func.date(Order.created).between(
                ngay_bat_dau.isoformat(),
                hom_nay.isoformat(),
            ),
        )
        .group_by(Product.id, Product.name)
        .order_by(
            func.sum(OrderItem.qty).desc(),
            Product.name.asc(),
        )
        .limit(5)
    ).all()

    return {
        "doanh_thu": doanh_thu,
        "so_don": so_don,
        "trung_binh": trung_binh,
        "giam_gia": giam_gia,
        "theo_ngay": theo_ngay,
        "ban_chay": [
            (
                row.ten,
                row.so_luong,
                row.doanh_thu_san_pham,
            )
            for row in ban_chay
        ],
    }
