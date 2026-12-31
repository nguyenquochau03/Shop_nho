import pytest
from sqlalchemy import event
from sqlalchemy.exc import IntegrityError
from test_shop import GIAO_HANG, chay_sql, dang_ky, db_query, post, them_san_pham

from extensions import db

THEM_DANH_GIA = (
    "INSERT INTO reviews(product_id,user_id,rating,comment,created) "
    "VALUES(?,?,?,'','2026-01-01 00:00:00')"
)


def mua_hang(client, pid, email="khach@example.com", trang_thai="Hoàn tất"):
    """Khách đăng ký, đặt hàng, rồi đơn được chuyển sang trạng thái cho trước."""
    dang_ky(client, email)
    post(client, f"/cart/{pid}", qty=1, mode="add")
    post(client, "/checkout", **GIAO_HANG)
    chay_sql("UPDATE orders SET status=? WHERE id=(SELECT MAX(id) FROM orders)", (trang_thai,))


def danh_gia(client, pid, diem, nhan_xet=""):
    return post(client, f"/product/{pid}/review", rating=diem, comment=nhan_xet)


def cac_danh_gia():
    return db_query("SELECT * FROM reviews ORDER BY id")


def hai_nguoi_danh_gia(client, pid, diem_1, diem_2):
    mua_hang(client, pid, "a@example.com")
    danh_gia(client, pid, diem_1)
    khach_2 = client.application.test_client()  # một trình duyệt khác
    mua_hang(khach_2, pid, "b@example.com")
    danh_gia(khach_2, pid, diem_2)


# ---------- ai được đánh giá, đánh giá thế nào ----------
def test_khach_da_nhan_hang_gui_duoc_danh_gia(client):
    pid = them_san_pham()
    mua_hang(client, pid)
    danh_gia(client, pid, 5, "Dùng tốt")

    dg = cac_danh_gia()
    assert len(dg) == 1
    assert (dg[0]["rating"], dg[0]["comment"]) == (5, "Dùng tốt")


def test_chua_mua_hang_khong_danh_gia_duoc(client):
    pid = them_san_pham()
    dang_ky(client)
    danh_gia(client, pid, 5)

    assert cac_danh_gia() == []


@pytest.mark.parametrize("trang_thai", ["Chờ xử lý", "Đang giao", "Đã hủy"])
def test_don_chua_hoan_tat_hoac_da_huy_khong_duoc_danh_gia(client, trang_thai):
    pid = them_san_pham()
    mua_hang(client, pid, trang_thai=trang_thai)
    danh_gia(client, pid, 5)

    assert cac_danh_gia() == []


@pytest.mark.parametrize("diem", ["0", "6", "-1", "abc", ""])
def test_diem_khong_hop_le_bi_tu_choi(client, diem):
    pid = them_san_pham()
    mua_hang(client, pid)
    danh_gia(client, pid, diem)

    assert cac_danh_gia() == []


def test_nhan_xet_qua_dai_bi_tu_choi(client):
    pid = them_san_pham()
    mua_hang(client, pid)
    danh_gia(client, pid, 5, "a" * 1001)

    assert cac_danh_gia() == []


def test_gui_lai_thi_cap_nhat_chu_khong_them_moi(client):
    pid = them_san_pham()
    mua_hang(client, pid)
    danh_gia(client, pid, 5, "Tốt")
    danh_gia(client, pid, 3, "Tạm được")

    dg = cac_danh_gia()
    assert len(dg) == 1
    assert (dg[0]["rating"], dg[0]["comment"]) == (3, "Tạm được")


# ---------- hiển thị ----------
def test_trang_san_pham_hien_diem_trung_binh_va_so_luot(client):
    pid = them_san_pham()
    hai_nguoi_danh_gia(client, pid, 4, 5)

    html = client.get(f"/product/{pid}").get_data(as_text=True)
    assert "4.5/5" in html
    assert "2 đánh giá" in html


def test_trang_chu_hien_diem_trung_binh(client):
    pid = them_san_pham()
    hai_nguoi_danh_gia(client, pid, 4, 5)

    assert "4.5/5" in client.get("/").get_data(as_text=True)


def test_khong_lo_email_nguoi_danh_gia(client):
    pid = them_san_pham()
    mua_hang(client, pid, "khach@example.com")
    danh_gia(client, pid, 5, "Tốt")

    html = client.get(f"/product/{pid}").get_data(as_text=True)
    assert "khach@example.com" not in html
    assert "kh***" in html


def test_nhan_xet_duoc_escape_html(client):
    pid = them_san_pham()
    mua_hang(client, pid)
    danh_gia(client, pid, 5, "<b>đậm</b>")

    html = client.get(f"/product/{pid}").get_data(as_text=True)
    assert "&lt;b&gt;" in html
    assert "<b>đậm</b>" not in html


def test_trang_chu_khong_truy_van_them_theo_tung_san_pham(client):
    cau_lenh = []

    def ghi_lai(conn, cursor, statement, parameters, context, executemany):
        cau_lenh.append(statement)

    def dem_cau_lenh():
        cau_lenh.clear()
        event.listen(db.engine, "before_cursor_execute", ghi_lai)
        try:
            client.get("/")
        finally:
            event.remove(db.engine, "before_cursor_execute", ghi_lai)
        return len(cau_lenh)

    dang_ky(client)
    uid = db_query("SELECT id FROM users")[0]["id"]
    truoc = dem_cau_lenh()  # 4 sản phẩm mẫu, chưa có đánh giá
    for i in range(4):
        pid = them_san_pham(f"Hàng {i}")
        chay_sql(THEM_DANH_GIA, (pid, uid, 5))
    sau = dem_cau_lenh()  # 8 sản phẩm trên trang, 4 sản phẩm có đánh giá

    assert truoc == sau


# ---------- xóa đánh giá và ràng buộc của database ----------
def test_chu_danh_gia_tu_xoa_duoc(client):
    pid = them_san_pham()
    mua_hang(client, pid)
    danh_gia(client, pid, 5)
    post(client, f"/reviews/{cac_danh_gia()[0]['id']}/delete")

    assert cac_danh_gia() == []


def test_nguoi_la_khong_xoa_duoc_nhung_admin_xoa_duoc(client):
    pid = them_san_pham()
    mua_hang(client, pid, "chu@example.com")
    danh_gia(client, pid, 5)
    rid = cac_danh_gia()[0]["id"]

    nguoi_la = client.application.test_client()
    dang_ky(nguoi_la, "la@example.com")
    post(nguoi_la, f"/reviews/{rid}/delete")
    assert len(cac_danh_gia()) == 1

    admin = client.application.test_client()
    dang_ky(admin, "admin@example.com")
    chay_sql("UPDATE users SET is_admin=TRUE WHERE email=?", ("admin@example.com",))
    post(admin, f"/reviews/{rid}/delete")
    assert cac_danh_gia() == []


def test_database_tu_chan_du_lieu_sai(client):
    pid = them_san_pham()
    dang_ky(client)
    uid = db_query("SELECT id FROM users")[0]["id"]
    them = THEM_DANH_GIA

    with pytest.raises(IntegrityError):
        chay_sql(them, (pid, uid, 7))  # điểm ngoài khoảng 1 đến 5

    chay_sql(them, (pid, uid, 5))
    with pytest.raises(IntegrityError):
        chay_sql(them, (pid, uid, 4))  # cùng một người đánh giá hai lần
