from datetime import date, timedelta

DIEU_KIEN_THONG_KE = """
    o.status != 'Đã hủy'
    AND date(o.created) BETWEEN ? AND ?
"""


def thong_ke(conn, so_ngay):
    hom_nay = date.today()
    khoang = (
        (hom_nay - timedelta(days=so_ngay - 1)).isoformat(),
        hom_nay.isoformat(),
    )

    tong = conn.execute(
        f"""
        SELECT
            COALESCE(SUM(o.total), 0) AS doanh_thu,
            COUNT(*) AS so_don,
            COALESCE(SUM(o.discount), 0) AS giam_gia
        FROM orders o
        WHERE {DIEU_KIEN_THONG_KE}
        """,
        khoang,
    ).fetchone()

    doanh_thu = tong["doanh_thu"]
    so_don = tong["so_don"]
    giam_gia = tong["giam_gia"]
    trung_binh = doanh_thu // so_don if so_don else 0

    rows = conn.execute(
        f"""
        SELECT
            date(o.created) AS ngay,
            COALESCE(SUM(o.total), 0) AS doanh_thu,
            COUNT(*) AS so_don
        FROM orders o
        WHERE {DIEU_KIEN_THONG_KE}
        GROUP BY date(o.created)
        """,
        khoang,
    ).fetchall()

    du_lieu_ngay = {row["ngay"]: (row["doanh_thu"], row["so_don"]) for row in rows}

    theo_ngay = []

    for i in range(so_ngay - 1, -1, -1):
        ngay_iso = (hom_nay - timedelta(days=i)).isoformat()
        doanh_thu_ngay, so_don_ngay = du_lieu_ngay.get(ngay_iso, (0, 0))
        theo_ngay.append((ngay_iso, doanh_thu_ngay, so_don_ngay))

    ban_chay = conn.execute(
        f"""
        SELECT
            p.name AS ten,
            SUM(oi.qty) AS so_luong,
            SUM(oi.qty * oi.price) AS doanh_thu_san_pham
        FROM order_items oi
        JOIN orders o ON o.id = oi.order_id
        JOIN products p ON p.id = oi.product_id
        WHERE {DIEU_KIEN_THONG_KE}
        GROUP BY p.id, p.name
        ORDER BY so_luong DESC, p.name ASC
        LIMIT 5
        """,
        khoang,
    ).fetchall()

    return {
        "doanh_thu": doanh_thu,
        "so_don": so_don,
        "trung_binh": trung_binh,
        "giam_gia": giam_gia,
        "theo_ngay": theo_ngay,
        "ban_chay": [
            (
                row["ten"],
                row["so_luong"],
                row["doanh_thu_san_pham"],
            )
            for row in ban_chay
        ],
    }
