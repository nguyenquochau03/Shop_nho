import io
import re
import struct
import zlib

from test_shop import dang_ky, db_query, post

import app as shop


def tao_png(r=255, g=0, b=0):
    """Tạo ảnh PNG 1x1 hợp lệ, không cần thư viện ngoài."""

    def khoi(loai, du_lieu):
        noi_dung = loai + du_lieu
        return struct.pack(">I", len(du_lieu)) + noi_dung + struct.pack(">I", zlib.crc32(noi_dung))

    ihdr = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    idat = zlib.compress(bytes([0, r, g, b]))
    return b"\x89PNG\r\n\x1a\n" + khoi(b"IHDR", ihdr) + khoi(b"IDAT", idat) + khoi(b"IEND", b"")


def tao_admin(client, email="admin@example.com"):
    dang_ky(client, email)
    conn = shop.db()
    with conn:
        conn.execute("UPDATE users SET is_admin=1 WHERE email=?", (email,))


def thu_muc_upload(client):
    return client.application.config["UPLOAD_DIR"]


def gui_san_pham(client, url="/admin/product/new", **thay_doi):
    """Gửi form thêm/sửa sản phẩm như trình duyệt (multipart)."""
    du_lieu = dict(
        name="Áo thun có ảnh",
        category="Thời trang",
        price=100000,
        stock=5,
        image="",
        description="",
    )
    du_lieu.update(thay_doi)
    return post(client, url, **du_lieu)


def anh(noi_dung, ten="ao-thun.png"):
    return (io.BytesIO(noi_dung), ten)


def san_pham(ten="Áo thun có ảnh"):
    return db_query("SELECT * FROM products WHERE name=?", (ten,))


def test_tai_anh_len_luu_duong_dan_va_hien_thi(client):
    tao_admin(client)
    noi_dung = tao_png()
    gui_san_pham(client, image_file=anh(noi_dung))

    duong_dan = san_pham()[0]["image"]
    assert duong_dan.startswith("/uploads/")

    resp = client.get(duong_dan)
    assert resp.status_code == 200
    assert resp.headers["Content-Type"].startswith("image/png")
    assert resp.headers["X-Content-Type-Options"] == "nosniff"
    assert resp.data == noi_dung
    assert f'src="{duong_dan}"' in client.get("/").get_data(as_text=True)


def test_ten_file_do_server_dat_khong_dung_ten_cua_nguoi_dung(client):
    tao_admin(client)
    gui_san_pham(client, image_file=anh(tao_png(), "../../ảnh của tôi.PNG"))

    duong_dan = san_pham()[0]["image"]
    assert re.fullmatch(r"/uploads/[0-9a-f]{32}\.png", duong_dan)
    assert [f.name for f in thu_muc_upload(client).iterdir()] == [duong_dan.split("/")[-1]]


def test_tu_choi_file_khong_phai_anh_du_ten_la_jpg(client):
    tao_admin(client)
    resp = gui_san_pham(client, image_file=anh(b"<h1>khong phai anh</h1>", "ao.jpg"))

    assert resp.status_code in (200, 400)
    assert san_pham() == []
    assert not thu_muc_upload(client).exists() or list(thu_muc_upload(client).iterdir()) == []


def test_tu_choi_file_qua_lon(client):
    tao_admin(client)
    qua_lon = tao_png() + b"0" * (3 * 1024 * 1024)
    resp = gui_san_pham(client, image_file=anh(qua_lon))

    assert resp.status_code == 413
    assert san_pham() == []


def test_khach_khong_tai_anh_len_duoc(client):
    dang_ky(client)
    resp = gui_san_pham(client, image_file=anh(tao_png()))

    assert resp.status_code == 403
    assert not thu_muc_upload(client).exists() or list(thu_muc_upload(client).iterdir()) == []


def test_van_dung_duoc_url_anh_ben_ngoai(client):
    tao_admin(client)
    gui_san_pham(client, image="https://example.com/a.png")

    assert san_pham()[0]["image"] == "https://example.com/a.png"


def test_thay_anh_moi_thi_xoa_file_cu(client):
    tao_admin(client)
    gui_san_pham(client, image_file=anh(tao_png(255, 0, 0)))
    cu = san_pham()[0]
    ten_cu = cu["image"].split("/")[-1]

    gui_san_pham(
        client,
        url=f"/admin/product/{cu['id']}",
        image=cu["image"],
        image_file=anh(tao_png(0, 0, 255)),
    )
    moi = san_pham()[0]["image"].split("/")[-1]

    assert moi != ten_cu
    assert not (thu_muc_upload(client) / ten_cu).exists()
    assert (thu_muc_upload(client) / moi).exists()
