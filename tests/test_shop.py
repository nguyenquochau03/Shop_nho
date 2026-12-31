from sqlalchemy import text

from extensions import db
from models import Product

MAT_KHAU = "matkhau123"
GIAO_HANG = dict(name="An", phone="0900000000", address="1 Lê Lợi")


# ---------- hàm hỗ trợ ----------
def chay_sql(sql, args=()):
    """Chạy một câu SQL (tham số viết bằng ?), trả về các dòng nếu có."""
    phan = sql.split("?")
    cau = phan[0] + "".join(f":p{i}{p}" for i, p in enumerate(phan[1:]))
    try:
        kq = db.session.execute(text(cau), {f"p{i}": v for i, v in enumerate(args)})
        dong = kq.mappings().all() if kq.returns_rows else []
        db.session.commit()
        return dong
    finally:
        db.session.remove()


db_query = chay_sql


def them_san_pham(ten="Sản phẩm thử", ton_kho=3, gia=100000):
    sp = Product(name=ten, category="Thử", price=gia, stock=ton_kho, active=True)
    db.session.add(sp)
    db.session.commit()
    pid = sp.id
    db.session.remove()
    return pid


def post(client, url, **data):
    """Gửi POST kèm token CSRF hợp lệ, như một form thật."""
    client.get("/")
    with client.session_transaction() as s:
        data["csrf"] = s["csrf"]
    return client.post(url, data=data)


def dang_ky(client, email="khach@example.com"):
    return post(client, "/register", email=email, password=MAT_KHAU)


def dang_ky_admin(client, email="admin@example.com"):
    dang_ky(client, email)
    chay_sql("UPDATE users SET is_admin=TRUE WHERE email=?", (email,))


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


def them_nhieu_san_pham(so_luong, tien_to="Mẫu"):
    for i in range(1, so_luong + 1):
        them_san_pham(f"{tien_to} {i:02d}", ton_kho=5)


# ---------- sắp xếp và phân trang ----------
def test_sap_xep_theo_gia(client):
    them_san_pham("Hàng rẻ nhất", gia=1000)
    them_san_pham("Hàng đắt nhất", gia=9000000)

    tang = client.get("/", query_string={"sort": "gia-tang"}).get_data(as_text=True)
    assert tang.index("Hàng rẻ nhất") < tang.index("Hàng đắt nhất")

    giam = client.get("/", query_string={"sort": "gia-giam"}).get_data(as_text=True)
    assert giam.index("Hàng đắt nhất") < giam.index("Hàng rẻ nhất")


def test_sort_khong_hop_le_van_chay(client):
    assert client.get("/", query_string={"sort": "bay-ba"}).status_code == 200


def test_phan_trang_8_san_pham_moi_trang(client):
    them_nhieu_san_pham(10)  # 4 sản phẩm mẫu + 10 = 14, tức 8 + 6
    trang_1 = client.get("/").get_data(as_text=True)
    trang_2 = client.get("/", query_string={"page": 2}).get_data(as_text=True)
    assert trang_1.count('class="card"') == 8
    assert trang_2.count('class="card"') == 6


def test_phan_trang_ket_hop_tim_kiem(client):
    them_nhieu_san_pham(10, "Cam")  # 10 sản phẩm khớp, trang 2 chỉ còn 2
    html = client.get("/", query_string={"q": "cam", "page": 2}).get_data(as_text=True)
    assert html.count('class="card"') == 2


def test_trang_khong_hop_le_khong_gay_loi(client):
    them_nhieu_san_pham(10)
    for page in ("abc", "0", "-3", "999"):
        assert client.get("/", query_string={"page": page}).status_code == 200
    cuoi = client.get("/", query_string={"page": 999}).get_data(as_text=True)
    assert cuoi.count('class="card"') == 6  # vượt quá thì hiện trang cuối


def test_link_phan_trang_giu_bo_loc(client):
    them_nhieu_san_pham(10, "Cam")
    html = client.get("/", query_string={"q": "cam", "sort": "gia-tang"}).get_data(as_text=True)
    assert "page=2" in html
    assert "q=cam" in html and "sort=gia-tang" in html
