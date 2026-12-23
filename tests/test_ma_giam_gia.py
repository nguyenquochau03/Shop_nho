import sqlite3
from datetime import date, timedelta

import pytest
from test_shop import GIAO_HANG, dang_ky, db_query, post, them_san_pham

import app as shop


def ngay(so_ngay):
    """Ngày cách hôm nay so_ngay ngày, dạng YYYY-MM-DD."""
    return (date.today() + timedelta(days=so_ngay)).isoformat()


def them_ma(code="GIAM10", kieu="percent", gia_tri=10, **tuy_chon):
    cot = dict(min_total=0, max_uses=None, used=0, expires=None, active=1)
    cot.update(tuy_chon)
    conn = shop.db()
    with conn:
        conn.execute(
            "INSERT INTO coupons(code,kind,value,min_total,max_uses,used,expires,active) "
            "VALUES(?,?,?,?,?,?,?,?)",
            (
                code,
                kieu,
                gia_tri,
                *[cot[k] for k in ("min_total", "max_uses", "used", "expires", "active")],
            ),
        )


def gio_hang_200k(client):
    """Khách đăng nhập, giỏ có 2 sản phẩm giá 100.000 (tạm tính 200.000)."""
    pid = them_san_pham(gia=100000, ton_kho=5)
    dang_ky(client)
    post(client, f"/cart/{pid}", qty=2, mode="add")
    return pid


# ---------- tính tiền ----------
def test_giam_phan_tram_lam_tron_xuong():
    assert shop.tinh_giam_gia("percent", 10, 200000) == 20000
    assert shop.tinh_giam_gia("percent", 15, 99999) == 14999  # 14999,85 làm tròn xuống


def test_giam_gia_khong_vuot_qua_tong_tien():
    assert shop.tinh_giam_gia("fixed", 50000, 30000) == 30000
    assert shop.tinh_giam_gia("percent", 100, 123456) == 123456


# ---------- áp mã trong giỏ hàng ----------
def test_ap_ma_hop_le_thi_tong_tien_giam(client):
    them_ma("GIAM10", "percent", 10)
    gio_hang_200k(client)
    post(client, "/cart/coupon", code="GIAM10")

    html = client.get("/cart").get_data(as_text=True)
    assert "180.000₫" in html  # tổng sau giảm
    assert "20.000₫" in html  # số tiền được giảm


def test_ma_khong_phan_biet_hoa_thuong_va_khoang_trang(client):
    them_ma("GIAM10")
    gio_hang_200k(client)
    post(client, "/cart/coupon", code="  giam10 ")

    with client.session_transaction() as s:
        assert s["coupon"] == "GIAM10"


@pytest.mark.parametrize(
    "code_nhap, tuy_chon",
    [
        ("KHONGCO", None),  # mã không tồn tại
        ("GIAM10", dict(expires=ngay(-1))),  # hết hạn từ hôm qua
        ("GIAM10", dict(min_total=500000)),  # chưa đủ giá trị đơn tối thiểu
        ("GIAM10", dict(max_uses=5, used=5)),  # hết lượt dùng
        ("GIAM10", dict(active=0)),  # đã bị tắt
    ],
)
def test_ma_khong_hop_le_bi_tu_choi(client, code_nhap, tuy_chon):
    if tuy_chon is not None:
        them_ma("GIAM10", **tuy_chon)
    gio_hang_200k(client)
    post(client, "/cart/coupon", code=code_nhap)

    with client.session_transaction() as s:
        assert "coupon" not in s


# ---------- đặt hàng và huỷ đơn ----------
def test_dat_hang_voi_ma_giam_gia(client):
    them_ma("GIAM10", max_uses=3)
    gio_hang_200k(client)
    post(client, "/cart/coupon", code="GIAM10")
    post(client, "/checkout", **GIAO_HANG)

    don = db_query("SELECT * FROM orders")[0]
    assert (don["total"], don["discount"], don["coupon_code"]) == (180000, 20000, "GIAM10")
    assert db_query("SELECT used FROM coupons")[0]["used"] == 1
    with client.session_transaction() as s:
        assert "coupon" not in s


def test_ma_het_luot_truoc_luc_dat_hang_thi_khong_tao_don(client):
    them_ma("GIAM10", max_uses=1)
    pid = gio_hang_200k(client)
    post(client, "/cart/coupon", code="GIAM10")
    # có người khác dùng mất lượt cuối cùng trước khi khách bấm đặt hàng
    conn = shop.db()
    with conn:
        conn.execute("UPDATE coupons SET used = 1")

    post(client, "/checkout", **GIAO_HANG)

    assert db_query("SELECT * FROM orders") == []
    assert db_query("SELECT stock FROM products WHERE id=?", (pid,))[0]["stock"] == 5


def test_huy_don_hoan_lai_luot_dung_ma(client):
    them_ma("GIAM10", max_uses=3)
    gio_hang_200k(client)
    post(client, "/cart/coupon", code="GIAM10")
    post(client, "/checkout", **GIAO_HANG)
    oid = db_query("SELECT id FROM orders")[0]["id"]
    assert db_query("SELECT used FROM coupons")[0]["used"] == 1

    post(client, f"/orders/{oid}/cancel")

    assert db_query("SELECT used FROM coupons")[0]["used"] == 0


# ---------- nâng cấp database cũ ----------
def test_nang_cap_database_cu_them_cot_va_bang_moi(tmp_path):
    cu = tmp_path / "cu.db"
    conn = sqlite3.connect(cu)
    with conn:
        conn.executescript(  # bảng orders như trước khi có mã giảm giá
            """
            CREATE TABLE users(
              id INTEGER PRIMARY KEY, email TEXT UNIQUE NOT NULL,
              password TEXT NOT NULL, is_admin INTEGER NOT NULL DEFAULT 0);
            CREATE TABLE orders(
              id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
              name TEXT NOT NULL, phone TEXT NOT NULL, address TEXT NOT NULL,
              total INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'Chờ xử lý',
              created TEXT NOT NULL DEFAULT (datetime('now','localtime')));
            INSERT INTO users(email,password) VALUES('a@b.c','x');
            INSERT INTO orders(user_id,name,phone,address,total) VALUES(1,'An','09','HN',150000);
            """
        )
    conn.close()

    app = shop.create_app(
        test_config={
            "TESTING": True,
            "DATABASE": cu,
            "UPLOAD_DIR": tmp_path / "uploads",
        }
    )

    with app.app_context():
        shop.init_db()

        conn = shop.db()
        cot = {r["name"] for r in conn.execute("PRAGMA table_info(orders)")}
        assert {"discount", "coupon_code"} <= cot

        don = conn.execute("SELECT total, discount FROM orders").fetchone()
        assert (don["total"], don["discount"]) == (150000, 0)

        so_ma = conn.execute("SELECT COUNT(*) FROM coupons").fetchone()[0]
        assert so_ma == 0
