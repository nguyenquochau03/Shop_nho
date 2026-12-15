import sqlite3

import app as shop

MAT_KHAU = "matkhau123"
GIAO_HANG = dict(name="An", phone="0900000000", address="1 Lê Lợi")


# ---------- hàm hỗ trợ ----------
def db_query(sql, args=()):
    conn = sqlite3.connect(shop.DB)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(sql, args).fetchall()
    conn.close()
    return rows


def them_san_pham(ten="Sản phẩm thử", ton_kho=3):
    conn = sqlite3.connect(shop.DB)
    with conn:
        pid = conn.execute(
            "INSERT INTO products(name,category,price,stock) VALUES(?,?,?,?)",
            (ten, "Thử", 100000, ton_kho),
        ).lastrowid
    conn.close()
    return pid


def post(client, url, **data):
    """Gửi POST kèm token CSRF hợp lệ, như một form thật."""
    client.get("/")  # tạo session và token
    with client.session_transaction() as s:
        data["csrf"] = s["csrf"]
    return client.post(url, data=data)


def dang_ky(client, email="khach@example.com"):
    return post(client, "/register", email=email, password=MAT_KHAU)


def dang_ky_admin(client, email="admin@example.com"):
    dang_ky(client, email)
    conn = sqlite3.connect(shop.DB)
    with conn:
        conn.execute("UPDATE users SET is_admin=1 WHERE email=?", (email,))
    conn.close()


# ---------- test ----------
def test_trang_chu_hien_san_pham_mau(client):
    html = client.get("/").get_data(as_text=True)
    assert "Áo thun cotton" in html


def test_tim_kiem_khong_phan_biet_hoa_thuong(client):
    html = client.get("/", query_string={"q": "ÁO THUN"}).get_data(as_text=True)
    assert "Áo thun cotton" in html


def test_khong_them_qua_ton_kho(client):
    pid = them_san_pham(ton_kho=3)
    post(client, f"/cart/{pid}", qty=10, mode="add")
    with client.session_transaction() as s:
        assert s["cart"] == {str(pid): 3}


def test_dat_hang_tru_kho(client):
    pid = them_san_pham(ton_kho=3)
    dang_ky(client)
    post(client, f"/cart/{pid}", qty=2, mode="add")
    post(client, "/checkout", **GIAO_HANG)
    assert len(db_query("SELECT * FROM orders")) == 1
    assert db_query("SELECT stock FROM products WHERE id=?", (pid,))[0]["stock"] == 1


def test_het_hang_giua_chung_thi_huy_ca_don(client):
    a = them_san_pham("Hàng A", ton_kho=5)
    b = them_san_pham("Hàng B", ton_kho=1)
    dang_ky(client)
    with client.session_transaction() as s:
        s["cart"] = {str(a): 1, str(b): 2}  # B chỉ còn 1 nên không đủ
    post(client, "/checkout", **GIAO_HANG)
    assert db_query("SELECT * FROM orders") == []
    assert db_query("SELECT stock FROM products WHERE id=?", (a,))[0]["stock"] == 5


def test_chi_chu_don_moi_huy_duoc(client):
    pid = them_san_pham(ton_kho=3)
    dang_ky(client, "chu@example.com")
    post(client, f"/cart/{pid}", qty=1, mode="add")
    post(client, "/checkout", **GIAO_HANG)
    oid = db_query("SELECT id FROM orders")[0]["id"]

    nguoi_la = client.application.test_client()  # một trình duyệt khác
    dang_ky(nguoi_la, "la@example.com")
    post(nguoi_la, f"/orders/{oid}/cancel")
    assert db_query("SELECT status FROM orders")[0]["status"] == "Chờ xử lý"

    post(client, f"/orders/{oid}/cancel")
    assert db_query("SELECT status FROM orders")[0]["status"] == "Đã hủy"
    assert db_query("SELECT stock FROM products WHERE id=?", (pid,))[0]["stock"] == 3


def test_khach_khong_vao_duoc_trang_quan_tri(client):
    dang_ky(client)
    assert client.get("/admin").status_code == 403


def test_chua_dang_nhap_bi_chuyen_ve_trang_dang_nhap(client):
    resp = client.get("/orders")
    assert resp.status_code == 302 and "/login" in resp.headers["Location"]


def test_post_thieu_token_csrf_bi_chan(client):
    assert client.post("/logout").status_code == 400


def test_doi_mat_khau_thanh_cong(client):
    dang_ky(client)

    # Đổi mật khẩu
    resp = post(
        client,
        "/account/password",
        old_password=MAT_KHAU,
        new_password="matkhau456",
        confirm_password="matkhau456",
    )

    assert resp.status_code == 302

    # Đăng xuất
    post(client, "/logout")

    # Đăng nhập bằng mật khẩu mới
    resp = post(client, "/login", email="khach@example.com", password="matkhau456")

    assert resp.status_code == 302
    assert "/login" not in resp.headers.get("Location", "")


def test_admin_huy_duoc_don_cua_khach(client):
    pid = them_san_pham(ton_kho=3)
    dang_ky(client, "khach@example.com")
    post(client, f"/cart/{pid}", qty=2, mode="add")
    post(client, "/checkout", **GIAO_HANG)
    oid = db_query("SELECT id FROM orders")[0]["id"]

    admin = client.application.test_client()  # trình duyệt khác, tài khoản khác
    dang_ky_admin(admin)
    post(admin, f"/orders/{oid}/cancel")

    assert db_query("SELECT status FROM orders WHERE id=?", (oid,))[0]["status"] == "Đã hủy"
    assert db_query("SELECT stock FROM products WHERE id=?", (pid,))[0]["stock"] == 3


def test_an_roi_khoi_phuc_san_pham(client):
    pid = them_san_pham("Sản phẩm cần khôi phục")

    # Đăng ký tài khoản admin
    dang_ky_admin(client)

    # Đăng xuất và đăng nhập lại để cập nhật quyền admin
    post(client, "/logout")
    post(client, "/login", email="admin@example.com", password=MAT_KHAU)

    # Ẩn sản phẩm
    post(client, f"/admin/product/{pid}/delete")

    html = client.get("/").get_data(as_text=True)
    assert "Sản phẩm cần khôi phục" not in html

    # Khôi phục sản phẩm
    post(client, f"/admin/product/{pid}/restore")

    html = client.get("/").get_data(as_text=True)
    assert "Sản phẩm cần khôi phục" in html
