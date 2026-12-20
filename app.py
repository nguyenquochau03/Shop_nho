import os
import re
import secrets
import sqlite3
from datetime import date, timedelta
from functools import wraps
from pathlib import Path

import click
from flask import (
    Flask,
    abort,
    flash,
    g,
    redirect,
    render_template,
    request,
    send_from_directory,
    session,
    url_for,
)
from markupsafe import Markup
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
    SESSION_COOKIE_SAMESITE="Lax",
)
DB = Path(__file__).with_name("shop.db")
STATUSES = ["Chờ xử lý", "Đang giao", "Hoàn tất"]

DIEU_KIEN_THONG_KE = """
    o.status != 'Đã hủy'
    AND date(o.created) BETWEEN ? AND ?
"""

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
    id INTEGER PRIMARY KEY, email TEXT UNIQUE NOT NULL,
    password TEXT NOT NULL, is_admin INTEGER NOT NULL DEFAULT 0);

CREATE TABLE IF NOT EXISTS products(
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, category TEXT NOT NULL,
    price INTEGER NOT NULL CHECK(price >= 0), stock INTEGER NOT NULL CHECK(stock >= 0),
    image TEXT DEFAULT '', description TEXT DEFAULT '', active INTEGER NOT NULL DEFAULT 1);

CREATE TABLE IF NOT EXISTS orders(
    id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
    name TEXT NOT NULL, phone TEXT NOT NULL, address TEXT NOT NULL,
    total INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'Chờ xử lý',
    created TEXT NOT NULL DEFAULT (datetime('now','localtime')));

CREATE TABLE IF NOT EXISTS order_items(
    order_id INTEGER NOT NULL REFERENCES orders(id),
    product_id INTEGER NOT NULL REFERENCES products(id),
    qty INTEGER NOT NULL, price INTEGER NOT NULL);

CREATE TABLE IF NOT EXISTS coupons(
    code TEXT PRIMARY KEY,
    kind TEXT NOT NULL CHECK(kind IN ('percent', 'fixed')),
    value INTEGER NOT NULL CHECK(value >= 0),
    min_total INTEGER NOT NULL DEFAULT 0 CHECK(min_total >= 0),
    max_uses INTEGER CHECK(max_uses IS NULL OR max_uses >= 0),
    used INTEGER NOT NULL DEFAULT 0 CHECK(used >= 0),
    expires TEXT,
    active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0, 1)),
    CHECK(kind != 'percent' OR value <= 100));

CREATE TABLE IF NOT EXISTS reviews (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id INTEGER NOT NULL REFERENCES products(id),
    user_id INTEGER NOT NULL REFERENCES users(id),
    rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5),
    comment TEXT NOT NULL DEFAULT '',
    created TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    UNIQUE(product_id, user_id));
"""


SEED = [
    ("Áo thun cotton", "Thời trang", 149000, 50, "Cotton 100%, thoáng mát."),
    ("Tai nghe Bluetooth", "Điện tử", 590000, 20, "Pin 24 giờ, chống ồn."),
    ("Bình giữ nhiệt 500ml", "Gia dụng", 220000, 35, "Inox 304, giữ nóng 12 giờ."),
    ("Balo laptop", "Thời trang", 450000, 15, "Chống nước, vừa laptop 15,6 inch."),
]

UPLOAD_DIR = Path(__file__).with_name("uploads")
MAX_UPLOAD_SIZE = 2 * 1024 * 1024  # 2 MB

app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_SIZE


def doan_loai_anh(data):
    """Nhận diện định dạng ảnh bằng chữ ký nhị phân."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png", "image/png"

    if data.startswith(b"\xff\xd8\xff"):
        return "jpg", "image/jpeg"

    if data.startswith((b"GIF87a", b"GIF89a")):
        return "gif", "image/gif"

    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp", "image/webp"

    raise ValueError("File tải lên không phải ảnh PNG, JPEG, GIF hoặc WEBP.")


def luu_anh(file):
    """Lưu ảnh với tên ngẫu nhiên do server tạo."""
    data = file.read()
    duoi, _ = doan_loai_anh(data)

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

    ten_file = f"{secrets.token_hex(16)}.{duoi}"
    duong_dan = UPLOAD_DIR / ten_file

    duong_dan.write_bytes(data)

    return f"/uploads/{ten_file}"


def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
        # LIKE của SQLite không phân biệt hoa/thường được với tiếng Việt
        g.db.create_function("fold", 1, str.casefold)
    return g.db


@app.teardown_appcontext
def close_db(_):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def init_db():
    conn = sqlite3.connect(DB)

    with conn:
        conn.executescript(SCHEMA)

        # Tạo bảng đánh giá sản phẩm.
        conn.execute("""
            CREATE TABLE IF NOT EXISTS reviews (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id INTEGER NOT NULL REFERENCES products(id),
                user_id INTEGER NOT NULL REFERENCES users(id),
                rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5),
                comment TEXT NOT NULL DEFAULT '',
                created TEXT NOT NULL DEFAULT (datetime('now','localtime')),
                UNIQUE(product_id, user_id)
            )
        """)

        # Nâng cấp bảng orders của database cũ.
        cot_orders = {row[1] for row in conn.execute("PRAGMA table_info(orders)")}

        if "discount" not in cot_orders:
            conn.execute("ALTER TABLE orders ADD COLUMN discount INTEGER NOT NULL DEFAULT 0")

        if "coupon_code" not in cot_orders:
            conn.execute("ALTER TABLE orders ADD COLUMN coupon_code TEXT")

        if not conn.execute("SELECT 1 FROM products").fetchone():
            conn.executemany(
                """
                INSERT INTO products(name,category,price,stock,description)
                VALUES(?,?,?,?,?)
                """,
                SEED,
            )

    conn.close()


init_db()
app.jinja_env.globals["csrf"] = lambda: Markup(
    f'<input type="hidden" name="csrf" value="{session["csrf"]}">'
)


def tinh_giam_gia(kieu, gia_tri, tong):
    if kieu == "percent":
        giam = tong * gia_tri // 100
    elif kieu == "fixed":
        giam = gia_tri
    else:
        raise ValueError("Loại mã giảm giá không hợp lệ.")

    return min(giam, tong)


def kiem_tra_ma(code, tong, conn=None):
    code = (code or "").strip().upper()
    conn = conn or db()

    ma = conn.execute("SELECT * FROM coupons WHERE code = ?", (code,)).fetchone()

    if not ma:
        return None, "Mã giảm giá không tồn tại."

    if not ma["active"]:
        return None, "Mã giảm giá đã bị tắt."

    if ma["expires"] and ma["expires"] < date.today().isoformat():
        return None, "Mã giảm giá đã hết hạn."

    if ma["max_uses"] is not None and ma["used"] >= ma["max_uses"]:
        return None, "Mã giảm giá đã hết lượt sử dụng."

    if tong < ma["min_total"]:
        return None, (f"Đơn hàng cần tối thiểu {vnd(ma['min_total'])} để dùng mã.")

    return ma, None


def thong_tin_giam_gia(tong):
    """Tính giảm giá lại từ database, không lấy số tiền từ session."""
    code = session.get("coupon")

    if not code:
        return None, 0

    ma, ly_do = kiem_tra_ma(code, tong)

    if not ma:
        session.pop("coupon", None)
        flash(ly_do, "danger")
        return None, 0

    return ma, tinh_giam_gia(ma["kind"], ma["value"], tong)


@app.template_filter("vnd")
def vnd(n):
    return f"{n:,}".replace(",", ".") + "₫"


@app.template_filter("an_email")
def an_email(email):
    if not email:
        return "***"

    return email[:2] + "***"


@app.before_request
def load_user_and_check_csrf():
    session.setdefault("csrf", secrets.token_hex(16))
    if request.method == "POST" and not secrets.compare_digest(
        request.form.get("csrf", "").encode(), session["csrf"].encode()
    ):
        abort(400)
    uid = session.get("uid")
    g.user = db().execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone() if uid else None


def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not g.user:
            flash("Vui lòng đăng nhập.")
            return redirect(url_for("auth", mode="login"))
        return view(*args, **kwargs)

    return wrapper


def admin_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not g.user or not g.user["is_admin"]:
            abort(403)
        return view(*args, **kwargs)

    return wrapper


def get_product(pid):
    row = db().execute("SELECT * FROM products WHERE id=? AND active=1", (pid,)).fetchone()
    return row or abort(404)


@app.post("/product/<int:pid>/review")
@login_required
def submit_review(pid):
    # Kiểm tra sản phẩm có tồn tại và đang hoạt động
    get_product(pid)

    # Lấy và kiểm tra điểm đánh giá
    raw_rating = request.form.get("rating", "").strip()

    try:
        rating = int(raw_rating)
    except (TypeError, ValueError):
        flash("Điểm đánh giá phải là số nguyên từ 1 đến 5.")
        return redirect(url_for("product", pid=pid))

    if not 1 <= rating <= 5:
        flash("Điểm đánh giá phải từ 1 đến 5.")
        return redirect(url_for("product", pid=pid))

    # Lấy nhận xét
    comment = request.form.get("comment", "").strip()

    if len(comment) > 1000:
        flash("Nhận xét không được vượt quá 1000 ký tự.")
        return redirect(url_for("product", pid=pid))

    if not da_nhan_hang(g.user["id"], pid):
        flash("Bạn cần nhận hàng thành công mới được đánh giá.", "error")
        return redirect(url_for("product", pid=pid))

    # Một người chỉ có một đánh giá cho mỗi sản phẩm.
    # Gửi lại sẽ cập nhật đánh giá cũ.
    conn = db()

    with conn:
        conn.execute(
            """
            INSERT INTO reviews(product_id, user_id, rating, comment)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(product_id, user_id)
            DO UPDATE SET
                rating = excluded.rating,
                comment = excluded.comment
            """,
            (pid, g.user["id"], rating, comment),
        )

    flash("Đánh giá sản phẩm thành công.")
    return redirect(url_for("product", pid=pid))


@app.post("/reviews/<int:rid>/delete")
@login_required
def delete_review(rid):
    review = (
        db()
        .execute(
            "SELECT id, user_id, product_id FROM reviews WHERE id = ?",
            (rid,),
        )
        .fetchone()
    )

    if not review:
        abort(404)

    if review["user_id"] != g.user["id"] and not g.user["is_admin"]:
        abort(403)

    pid = review["product_id"]

    db().execute(
        "DELETE FROM reviews WHERE id = ?",
        (rid,),
    )
    db().commit()

    flash("Đã xóa đánh giá.", "success")
    return redirect(url_for("product", pid=pid))


def cart_items():
    items = []
    for pid, qty in session.get("cart", {}).items():
        p = db().execute("SELECT * FROM products WHERE id=? AND active=1", (pid,)).fetchone()
        if p:
            items.append((p, qty))
    return items, sum(p["price"] * qty for p, qty in items)


def fetch_orders(where="", args=()):
    rows = db().execute(f"SELECT * FROM orders {where} ORDER BY id DESC", args).fetchall()
    return [
        (
            o,
            db()
            .execute(
                "SELECT i.*, p.name FROM order_items i JOIN products p ON p.id=i.product_id WHERE order_id=?",
                (o["id"],),
            )
            .fetchall(),
        )
        for o in rows
    ]


def thong_ke(conn, so_ngay):
    hom_nay = date.today()
    khoang = (
        (hom_nay - timedelta(days=so_ngay - 1)).isoformat(),
        hom_nay.isoformat(),
    )

    # Tổng doanh thu, số đơn và giảm giá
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

    # Doanh thu và số đơn theo ngày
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

    # Bổ sung những ngày không có đơn hàng
    theo_ngay = []

    for i in range(so_ngay - 1, -1, -1):
        ngay_iso = (hom_nay - timedelta(days=i)).isoformat()
        doanh_thu_ngay, so_don_ngay = du_lieu_ngay.get(ngay_iso, (0, 0))
        theo_ngay.append((ngay_iso, doanh_thu_ngay, so_don_ngay))

    # Top 5 sản phẩm bán chạy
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


@app.route("/")
def index():
    q = request.args.get("q", "").strip()
    cat = request.args.get("cat", "")
    sort = request.args.get("sort", "")

    order_by = {
        "gia-tang": "products.price ASC, products.id DESC",
        "gia-giam": "products.price DESC, products.id DESC",
    }.get(sort, "products.id DESC")

    sql = """
        SELECT products.*,
               COALESCE(r.avg_rating, 0) AS avg_rating,
               COALESCE(r.n_reviews, 0) AS n_reviews
        FROM products
        LEFT JOIN (
            SELECT product_id,
                   AVG(rating) AS avg_rating,
                   COUNT(*) AS n_reviews
            FROM reviews
            GROUP BY product_id
        ) r ON r.product_id = products.id
        WHERE products.active = 1
    """
    args = []

    if q:
        sql += " AND fold(products.name) LIKE ?"
        args.append(f"%{q.casefold()}%")

    if cat:
        sql += " AND products.category = ?"
        args.append(cat)

    # Đếm sản phẩm riêng, không cần JOIN bảng reviews
    count_sql = "SELECT COUNT(*) FROM products WHERE active=1"

    if q:
        count_sql += " AND fold(name) LIKE ?"

    if cat:
        count_sql += " AND category=?"

    total = db().execute(count_sql, args).fetchone()[0]

    per_page = 8
    total_pages = max(1, (total + per_page - 1) // per_page)

    try:
        page = int(request.args.get("page", 1))
    except (TypeError, ValueError):
        page = 1

    page = max(1, min(page, total_pages))
    offset = (page - 1) * per_page

    products = (
        db()
        .execute(
            f"{sql} ORDER BY {order_by} LIMIT ? OFFSET ?",
            (*args, per_page, offset),
        )
        .fetchall()
    )

    cats = db().execute("SELECT DISTINCT category FROM products WHERE active=1").fetchall()

    return render_template(
        "index.html",
        products=products,
        cats=cats,
        q=q,
        cat=cat,
        sort=sort,
        page=page,
        total_pages=total_pages,
    )


@app.route("/product/<int:pid>")
def product(pid):
    p = get_product(pid)

    duoc_danh_gia = g.user is not None and da_nhan_hang(g.user["id"], pid)

    reviews = (
        db()
        .execute(
            """
        SELECT r.*,
               substr(
                    u.email,
                    1,
                    CASE
                        WHEN instr(u.email, '@') > 1
                        THEN min(2, instr(u.email, '@') - 1)
                        ELSE 1
                    END
                ) || '***' AS email_mask
        FROM reviews r
        JOIN users u ON u.id = r.user_id
        WHERE r.product_id = ?
        ORDER BY r.created DESC, r.id DESC
        """,
            (pid,),
        )
        .fetchall()
    )

    stats = (
        db()
        .execute(
            """
        SELECT AVG(rating) AS avg_rating,
               COUNT(*) AS n_reviews
        FROM reviews
        WHERE product_id = ?
        """,
            (pid,),
        )
        .fetchone()
    )

    return render_template(
        "product.html",
        p=p,
        duoc_danh_gia=duoc_danh_gia,
        reviews=reviews,
        avg_rating=stats["avg_rating"] or 0,
        n_reviews=stats["n_reviews"],
    )


@app.route("/cart")
def cart():
    items, total = cart_items()
    ma, discount = thong_tin_giam_gia(total)

    return render_template(
        "cart.html",
        items=items,
        total=total,
        coupon=ma,
        discount=discount,
        final_total=total - discount,
    )


@app.post("/cart/<int:pid>")
def update_cart(pid):
    p = get_product(pid)
    items = dict(session.get("cart", {}))
    key = str(pid)
    qty = request.form.get("qty", 1, type=int)
    if request.form.get("mode") == "add":
        qty += items.get(key, 0)
    qty = min(qty, p["stock"])
    if qty > 0:
        items[key] = qty
    else:
        items.pop(key, None)
    session["cart"] = items
    return redirect(url_for("cart"))


@app.post("/cart/clear")
def clear_cart():
    session.pop("cart", None)
    flash("Đã xoá toàn bộ giỏ hàng.", "success")
    return redirect(url_for("cart"))


@app.post("/cart/coupon")
def apply_coupon():
    code = request.form.get("code", "").strip().upper()

    if not code:
        session.pop("coupon", None)
        flash("Vui lòng nhập mã giảm giá.", "danger")
        return redirect(url_for("cart"))

    _, tong = cart_items()
    ma, ly_do = kiem_tra_ma(code, tong)

    if not ma:
        session.pop("coupon", None)
        flash(ly_do, "danger")
    else:
        session["coupon"] = ma["code"]
        flash(f"Đã áp dụng mã {ma['code']}.", "success")

    return redirect(url_for("cart"))


@app.post("/checkout")
@login_required
def checkout():
    items, total = cart_items()
    info = [request.form.get(k, "").strip() for k in ("name", "phone", "address")]

    if not items or not all(info):
        flash("Giỏ hàng trống hoặc thiếu thông tin giao hàng.")
        return redirect(url_for("cart"))

    code = session.get("coupon")
    discount = 0
    coupon_code = None
    conn = db()

    try:
        with conn:
            # Kiểm tra mã lại ngay lúc đặt hàng.
            if code:
                ma, ly_do = kiem_tra_ma(code, total, conn)

                if not ma:
                    raise LoiMaGiamGia(f"Mã giảm giá không hợp lệ: {ly_do}")

                discount = tinh_giam_gia(ma["kind"], ma["value"], total)
                coupon_code = ma["code"]

                # Chỉ một khách có thể lấy lượt cuối cùng.
                cur = conn.execute(
                    """
                    UPDATE coupons
                    SET used = used + 1
                    WHERE code = ?
                      AND active = 1
                      AND (max_uses IS NULL OR used < max_uses)
                      AND (expires IS NULL OR expires >= ?)
                    """,
                    (coupon_code, date.today().isoformat()),
                )

                if cur.rowcount != 1:
                    raise LoiMaGiamGia("Mã giảm giá vừa hết lượt sử dụng. Vui lòng kiểm tra lại.")

            final_total = total - discount

            oid = conn.execute(
                """
                INSERT INTO orders(
                    user_id, name, phone, address,
                    total, discount, coupon_code
                )
                VALUES(?,?,?,?,?,?,?)
                """,
                (
                    g.user["id"],
                    *info,
                    final_total,
                    discount,
                    coupon_code,
                ),
            ).lastrowid

            for p, qty in items:
                cur = conn.execute(
                    """
                    UPDATE products
                    SET stock = stock - ?
                    WHERE id = ? AND stock >= ?
                    """,
                    (qty, p["id"], qty),
                )

                if cur.rowcount != 1:
                    raise ValueError(f"Sản phẩm {p['name']} không đủ hàng.")

                conn.execute(
                    "INSERT INTO order_items VALUES(?,?,?,?)", (oid, p["id"], qty, p["price"])
                )

    except LoiMaGiamGia as e:
        session.pop("coupon", None)
        flash(str(e), "danger")
        return redirect(url_for("cart"))

    except ValueError as e:
        flash(str(e), "danger")
        return redirect(url_for("cart"))

    session.pop("cart", None)
    session.pop("coupon", None)

    flash("Đặt hàng thành công!", "success")
    return redirect(url_for("orders"))


@app.route("/account/password", methods=["GET", "POST"])
@login_required
def change_password():
    if request.method == "POST":
        old_password = request.form.get("old_password", "")
        new_password = request.form.get("new_password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not check_password_hash(g.user["password"], old_password):
            flash("Mật khẩu hiện tại không chính xác.", "danger")
            return redirect(url_for("change_password"))

        if len(new_password) < 8:
            flash("Mật khẩu mới phải có ít nhất 8 ký tự.", "danger")
            return redirect(url_for("change_password"))

        if new_password != confirm_password:
            flash("Mật khẩu xác nhận không khớp.", "danger")
            return redirect(url_for("change_password"))

        with db() as conn:
            conn.execute(
                "UPDATE users SET password=? WHERE id=?",
                (generate_password_hash(new_password), g.user["id"]),
            )

        flash("Đổi mật khẩu thành công!", "success")
        return redirect(url_for("change_password"))

    return render_template("password.html")


@app.route("/<any(login, register):mode>", methods=["GET", "POST"])
def auth(mode):
    if request.method == "POST":
        email = request.form["email"].strip().lower()
        password = request.form["password"]
        if mode == "register":
            if len(password) < 8:
                flash("Mật khẩu cần ít nhất 8 ký tự.")
                return redirect(request.path)
            try:
                with db() as conn:
                    conn.execute(
                        "INSERT INTO users(email,password) VALUES(?,?)",
                        (email, generate_password_hash(password)),
                    )
            except sqlite3.IntegrityError:
                flash("Email đã được đăng ký.")
                return redirect(request.path)
        user = db().execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        if user and check_password_hash(user["password"], password):
            items = session.get("cart", {})
            session.clear()  # chống session fixation
            session.update(uid=user["id"], cart=items)
            return redirect(url_for("index"))
        flash("Sai email hoặc mật khẩu.")
    return render_template("auth.html", mode=mode)


@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))


@app.route("/orders")
@login_required
def orders():
    return render_template("orders.html", orders=fetch_orders("WHERE user_id=?", (g.user["id"],)))


@app.post("/orders/<int:oid>/cancel")
@login_required
def cancel_order(oid):
    conn = db()

    try:
        with conn:
            don = conn.execute(
                """
                SELECT coupon_code FROM orders
                WHERE id = ?
                  AND status = 'Chờ xử lý'
                  AND (user_id = ? OR ? = 1)
                """,
                (oid, g.user["id"], g.user["is_admin"]),
            ).fetchone()

            if not don:
                raise ValueError("Không thể hủy đơn hàng này.")

            cur = conn.execute(
                """
                UPDATE orders SET status = 'Đã hủy'
                WHERE id = ? AND status = 'Chờ xử lý'
                  AND (user_id = ? OR ? = 1)
                """,
                (oid, g.user["id"], g.user["is_admin"]),
            )

            if cur.rowcount != 1:
                raise ValueError("Không thể hủy đơn hàng này.")

            lines = conn.execute(
                """
                SELECT product_id, qty
                FROM order_items WHERE order_id = ?
                """,
                (oid,),
            ).fetchall()

            for line in lines:
                conn.execute(
                    "UPDATE products SET stock = stock + ? WHERE id = ?",
                    (line["qty"], line["product_id"]),
                )

            if don["coupon_code"]:
                conn.execute(
                    """
                    UPDATE coupons
                    SET used = used - 1
                    WHERE code = ? AND used > 0
                    """,
                    (don["coupon_code"],),
                )

    except ValueError as e:
        flash(str(e), "danger")
    else:
        flash("Đã hủy đơn hàng và hoàn lại số lượng vào kho.", "success")

    return redirect(url_for("admin" if g.user["is_admin"] else "orders"))


@app.route("/uploads/<name>")
def uploaded_image(name):
    cac_loai_anh = {
        "png": "image/png",
        "jpg": "image/jpeg",
        "gif": "image/gif",
        "webp": "image/webp",
    }

    match = re.fullmatch(r"[0-9a-f]{32}\.(png|jpg|gif|webp)", name)

    if not match:
        abort(404)

    response = send_from_directory(
        UPLOAD_DIR,
        name,
        mimetype=cac_loai_anh[match.group(1)],
    )
    response.headers["X-Content-Type-Options"] = "nosniff"

    return response


@app.route("/admin")
@admin_required
def admin():
    products = db().execute("SELECT * FROM products WHERE active=1 ORDER BY id DESC").fetchall()
    return render_template(
        "admin.html", products=products, orders=fetch_orders(), statuses=STATUSES
    )


@app.route("/admin/product/new", methods=["GET", "POST"])
@app.route("/admin/product/<int:pid>", methods=["GET", "POST"])
@admin_required
def edit_product(pid=None):
    p = get_product(pid) if pid else None

    if request.method == "POST":
        f = request.form
        name = f.get("name", "").strip()
        category = f.get("category", "").strip()

        if not name or not category:
            flash("Tên sản phẩm và danh mục không được để trống.", "danger")
            return render_template("product_form.html", p=p, form_data=f)

        image_file = request.files.get("image_file")
        anh_moi = None

        # Mặc định giữ URL ảnh hiện tại hoặc URL được nhập.
        image = f.get("image", "").strip()

        if image_file and image_file.filename:
            try:
                anh_moi = luu_anh(image_file)
                image = anh_moi
            except ValueError as e:
                flash(str(e), "danger")
                return render_template("product_form.html", p=p, form_data=f), 400

        values = (
            name,
            category,
            max(f.get("price", 0, type=int), 0),
            max(f.get("stock", 0, type=int), 0),
            image,
            f.get("description", "").strip(),
        )

        anh_cu = p["image"] if p else ""

        try:
            with db() as conn:
                if p:
                    conn.execute(
                        "UPDATE products SET name=?,category=?,price=?,stock=?,image=?,"
                        "description=? WHERE id=?",
                        (*values, pid),
                    )
                else:
                    conn.execute(
                        "INSERT INTO products(name,category,price,stock,image,description) "
                        "VALUES(?,?,?,?,?,?)",
                        values,
                    )
        except Exception:
            # Database lỗi thì dọn file mới đã tạo để tránh file mồ côi.
            if anh_moi:
                (UPLOAD_DIR / Path(anh_moi).name).unlink(missing_ok=True)
            raise

        # Chỉ xóa ảnh cũ sau khi database đã cập nhật thành công.
        if anh_cu.startswith("/uploads/") and image != anh_cu:
            ten_cu = anh_cu.removeprefix("/uploads/")

            if re.fullmatch(r"[0-9a-f]{32}\.(png|jpg|gif|webp)", ten_cu):
                (UPLOAD_DIR / ten_cu).unlink(missing_ok=True)

        flash("Cập nhật sản phẩm thành công." if p else "Thêm sản phẩm thành công.", "success")
        return redirect(url_for("admin"))

    return render_template("product_form.html", p=p, form_data={})


@app.route("/admin/hidden-products")
@admin_required
def hidden_products():
    products = db().execute("SELECT * FROM products WHERE active=0 ORDER BY id DESC").fetchall()

    return render_template("hidden_products.html", products=products)


@app.post("/admin/product/<int:pid>/restore")
@admin_required
def restore_product(pid):
    with db() as conn:
        cur = conn.execute("UPDATE products SET active=1 WHERE id=? AND active=0", (pid,))

    if cur.rowcount == 1:
        flash("Đã khôi phục sản phẩm thành công.", "success")
    else:
        flash("Sản phẩm không tồn tại hoặc đã được khôi phục.", "danger")

    return redirect(url_for("hidden_products"))


@app.post("/admin/product/<int:pid>/delete")
@admin_required
def delete_product(pid):
    with db() as conn:  # ẩn thay vì xoá để giữ lịch sử đơn hàng
        conn.execute("UPDATE products SET active=0 WHERE id=?", (pid,))
    return redirect(url_for("admin"))


@app.post("/admin/order/<int:oid>")
@admin_required
def order_status(oid):
    status = request.form.get("status")
    if status in STATUSES:
        with db() as conn:
            conn.execute("UPDATE orders SET status=? WHERE id=?", (status, oid))
    return redirect(url_for("admin"))


@app.get("/admin/stats")
@admin_required
def admin_stats():
    days = request.args.get("days", 30, type=int)

    if days not in (7, 30, 90):
        days = 30

    stats = thong_ke(db(), days)

    return render_template(
        "stats.html",
        stats=stats,
        days=days,
    )


@app.cli.command("create-admin")
@click.argument("email")
@click.password_option()
def create_admin(email, password):
    with db() as conn:
        conn.execute(
            "INSERT INTO users(email,password,is_admin) VALUES(?,?,1) "
            "ON CONFLICT(email) DO UPDATE SET password=excluded.password, is_admin=1",
            (email.strip().lower(), generate_password_hash(password)),
        )
    click.echo("Đã tạo tài khoản quản trị.")


@app.cli.command("create-coupon")
@click.argument("code")
@click.argument("kind", type=click.Choice(["percent", "fixed"]))
@click.argument("value", type=int)
@click.option("--min", "min_total", type=click.IntRange(min=0), default=0)
@click.option("--max-uses", type=click.IntRange(min=1), default=None)
@click.option("--expires", default=None)
def create_coupon(code, kind, value, min_total, max_uses, expires):
    code = code.strip().upper()

    if not code:
        raise click.BadParameter("Mã không được để trống.")

    if value < 0:
        raise click.BadParameter("Giá trị giảm không được âm.")

    if kind == "percent" and value > 100:
        raise click.BadParameter("Phần trăm giảm không được vượt quá 100.")

    if expires:
        try:
            expires = date.fromisoformat(expires).isoformat()
        except ValueError:
            raise click.BadParameter("Ngày hết hạn phải có dạng YYYY-MM-DD.") from None

    try:
        with db() as conn:
            conn.execute(
                """
                INSERT INTO coupons(
                    code, kind, value, min_total, max_uses
                )
                VALUES(?,?,?,?,?)
                """,
                (code, kind, value, min_total, max_uses),
            )

            if expires:
                conn.execute("UPDATE coupons SET expires = ? WHERE code = ?", (expires, code))

    except sqlite3.IntegrityError:
        raise click.ClickException("Mã đã tồn tại hoặc dữ liệu không hợp lệ.") from None

    click.echo(f"Đã tạo mã giảm giá {code}.")


# =========Helper============
class LoiMaGiamGia(ValueError):
    """Lỗi do mã giảm giá, khác với lỗi nghiệp vụ khác."""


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


# =========Main============
if __name__ == "__main__":
    app.run()
