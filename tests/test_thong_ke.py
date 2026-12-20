import sqlite3
from datetime import date, timedelta

from test_shop import dang_ky, them_san_pham

import app as shop


def ghi_sql(sql, args=()):
    conn = sqlite3.connect(shop.DB)
    try:
        with conn:
            return conn.execute(sql, args).lastrowid
    finally:
        conn.close()


def tao_khach(email="khach@example.com"):
    return ghi_sql("INSERT INTO users(email,password) VALUES(?,'x')", (email,))


def them_don(uid, ngay_truoc, tong, trang_thai="Hoàn tất", giam=0, dong=()):
    """Thêm đơn cách hôm nay `ngay_truoc` ngày; dong = [(product_id, so_luong, gia_luc_mua)]."""
    oid = ghi_sql(
        "INSERT INTO orders(user_id,name,phone,address,total,status,discount,created) "
        "VALUES(?,?,?,?,?,?,?,datetime('now','localtime',?))",
        (uid, "An", "0900000000", "HN", tong, trang_thai, giam, f"-{ngay_truoc} days"),
    )
    for pid, so_luong, gia in dong:
        ghi_sql("INSERT INTO order_items VALUES(?,?,?,?)", (oid, pid, so_luong, gia))
    return oid


def lay_thong_ke(so_ngay=30):
    conn = sqlite3.connect(shop.DB)
    conn.row_factory = sqlite3.Row
    try:
        return shop.thong_ke(conn, so_ngay)
    finally:
        conn.close()


def dang_ky_admin(client, email="admin@example.com"):
    dang_ky(client, email)
    ghi_sql("UPDATE users SET is_admin=1 WHERE email=?", (email,))


# ---------- tính số liệu ----------
def test_bo_qua_don_da_huy(client):
    uid = tao_khach()
    them_don(uid, 0, 100000)
    them_don(uid, 1, 200000, "Chờ xử lý")
    them_don(uid, 0, 500000, "Đã hủy")

    tk = lay_thong_ke()
    assert (tk["doanh_thu"], tk["so_don"], tk["trung_binh"]) == (300000, 2, 150000)


def test_chi_tinh_don_trong_khoang_ngay(client):
    them_don(tao_khach(), 40, 700000)

    assert lay_thong_ke(30)["doanh_thu"] == 0
    assert lay_thong_ke(90)["doanh_thu"] == 700000


def test_bien_cua_khoang_ngay(client):
    uid = tao_khach()
    them_don(uid, 6, 100000)  # 7 ngày gần nhất gồm hôm nay và 6 ngày trước
    them_don(uid, 7, 900000)  # ngày thứ 8: nằm ngoài

    assert lay_thong_ke(7)["doanh_thu"] == 100000


def test_doanh_thu_theo_ngay_du_ngay_va_dung_thu_tu(client):
    uid = tao_khach()
    them_don(uid, 0, 100000)
    them_don(uid, 2, 50000)
    them_don(uid, 2, 25000)

    tk = lay_thong_ke(7)
    hom_nay = date.today()
    cac_ngay = [(hom_nay - timedelta(days=i)).isoformat() for i in range(6, -1, -1)]
    assert [d[0] for d in tk["theo_ngay"]] == cac_ngay  # cũ đến mới, không thiếu ngày nào
    theo_ngay = {d[0]: (d[1], d[2]) for d in tk["theo_ngay"]}
    assert theo_ngay[hom_nay.isoformat()] == (100000, 1)
    assert theo_ngay[(hom_nay - timedelta(days=2)).isoformat()] == (75000, 2)
    assert sum(d[1] for d in tk["theo_ngay"]) == tk["doanh_thu"]


def test_ban_chay_theo_so_luong_va_gia_luc_mua(client):
    uid = tao_khach()
    a = them_san_pham("Hàng A")
    b = them_san_pham("Hàng B")
    c = them_san_pham("Hàng C")
    them_don(uid, 0, 300000, dong=[(a, 3, 100000)])
    them_don(uid, 0, 250000, dong=[(b, 5, 50000)])
    them_don(uid, 0, 9000000, "Đã hủy", dong=[(c, 100, 90000)])
    ghi_sql("UPDATE products SET price=999999 WHERE id=?", (a,))  # giá hiện tại đổi sau này

    ban_chay = lay_thong_ke()["ban_chay"]
    assert ban_chay == [("Hàng B", 5, 250000), ("Hàng A", 3, 300000)]


def test_ban_chay_toi_da_5_san_pham(client):
    uid = tao_khach()
    for i in range(7):
        pid = them_san_pham(f"Hàng {i}")
        them_don(uid, 0, 10000 * (i + 1), dong=[(pid, i + 1, 10000)])

    ban_chay = lay_thong_ke()["ban_chay"]
    assert [x[1] for x in ban_chay] == [7, 6, 5, 4, 3]


def test_tong_giam_gia_khong_tinh_don_da_huy(client):
    uid = tao_khach()
    them_don(uid, 0, 90000, giam=10000)
    them_don(uid, 0, 50000, giam=5000)
    them_don(uid, 0, 1000, "Đã hủy", giam=999)

    assert lay_thong_ke()["giam_gia"] == 15000


def test_chua_co_don_nao_thi_toan_so_0(client):
    tk = lay_thong_ke(7)

    assert (tk["doanh_thu"], tk["so_don"], tk["trung_binh"], tk["giam_gia"]) == (0, 0, 0, 0)
    assert tk["ban_chay"] == []
    assert len(tk["theo_ngay"]) == 7
    assert all(d[1] == 0 and d[2] == 0 for d in tk["theo_ngay"])


# ---------- trang thống kê ----------
def test_khach_khong_xem_duoc_thong_ke(client):
    dang_ky(client)

    assert client.get("/admin/stats").status_code == 403


def test_admin_xem_duoc_va_thay_so_lieu(client):
    them_don(tao_khach(), 0, 123000)
    dang_ky_admin(client)

    resp = client.get("/admin/stats")
    assert resp.status_code == 200
    assert "123.000₫" in resp.get_data(as_text=True)


def test_tham_so_days_chi_nhan_gia_tri_cho_phep(client):
    them_don(tao_khach(), 40, 777000)
    dang_ky_admin(client)

    assert "777.000₫" not in client.get("/admin/stats", query_string={"days": 9999}).get_data(
        as_text=True
    )
    assert "777.000₫" in client.get("/admin/stats", query_string={"days": 90}).get_data(
        as_text=True
    )
    assert client.get("/admin/stats", query_string={"days": "abc"}).status_code == 200
