import re
from datetime import date

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    g,
    redirect,
    render_template,
    request,
    send_from_directory,
    session,
    url_for,
)

from database import db
from security import login_required
from services.cart import cart_items
from services.coupons import (
    LoiMaGiamGia,
    kiem_tra_ma,
    thong_tin_giam_gia,
    tinh_giam_gia,
)
from services.orders import da_nhan_hang, fetch_orders
from services.products import get_product

main_bp = Blueprint("main", __name__)


@main_bp.route("/")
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


@main_bp.route("/product/<int:pid>")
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


@main_bp.post("/product/<int:pid>/review")
@login_required
def submit_review(pid):
    get_product(pid)

    raw_rating = request.form.get("rating", "").strip()

    try:
        rating = int(raw_rating)
    except (TypeError, ValueError):
        flash("Điểm đánh giá phải là số nguyên từ 1 đến 5.")
        return redirect(url_for("main.product", pid=pid))

    if not 1 <= rating <= 5:
        flash("Điểm đánh giá phải từ 1 đến 5.")
        return redirect(url_for("main.product", pid=pid))

    comment = request.form.get("comment", "").strip()

    if len(comment) > 1000:
        flash("Nhận xét không được vượt quá 1000 ký tự.")
        return redirect(url_for("main.product", pid=pid))

    if not da_nhan_hang(g.user["id"], pid):
        flash("Bạn cần nhận hàng thành công mới được đánh giá.", "error")
        return redirect(url_for("main.product", pid=pid))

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
    return redirect(url_for("main.product", pid=pid))


@main_bp.post("/reviews/<int:rid>/delete")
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
    return redirect(url_for("main.product", pid=pid))


@main_bp.route("/cart")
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


@main_bp.post("/cart/<int:pid>")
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
    return redirect(url_for("main.cart"))


@main_bp.post("/cart/clear")
def clear_cart():
    session.pop("cart", None)
    flash("Đã xoá toàn bộ giỏ hàng.", "success")
    return redirect(url_for("main.cart"))


@main_bp.post("/cart/coupon")
def apply_coupon():
    code = request.form.get("code", "").strip().upper()

    if not code:
        session.pop("coupon", None)
        flash("Vui lòng nhập mã giảm giá.", "danger")
        return redirect(url_for("main.cart"))

    _, tong = cart_items()
    ma, ly_do = kiem_tra_ma(code, tong)

    if not ma:
        session.pop("coupon", None)
        flash(ly_do, "danger")
    else:
        session["coupon"] = ma["code"]
        flash(f"Đã áp dụng mã {ma['code']}.", "success")

    return redirect(url_for("main.cart"))


@main_bp.post("/checkout")
@login_required
def checkout():
    items, total = cart_items()
    info = [request.form.get(k, "").strip() for k in ("name", "phone", "address")]

    if not items or not all(info):
        flash("Giỏ hàng trống hoặc thiếu thông tin giao hàng.")
        return redirect(url_for("main.cart"))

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
                    "INSERT INTO order_items VALUES(?,?,?,?)",
                    (oid, p["id"], qty, p["price"]),
                )

    except LoiMaGiamGia as e:
        session.pop("coupon", None)
        flash(str(e), "danger")
        return redirect(url_for("main.cart"))

    except ValueError as e:
        flash(str(e), "danger")
        return redirect(url_for("main.cart"))

    session.pop("cart", None)
    session.pop("coupon", None)

    flash("Đặt hàng thành công!", "success")
    return redirect(url_for("main.orders"))


@main_bp.route("/orders")
@login_required
def orders():
    return render_template(
        "orders.html",
        orders=fetch_orders(
            "WHERE user_id=?",
            (g.user["id"],),
        ),
    )


@main_bp.post("/orders/<int:oid>/cancel")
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
        flash(
            "Đã hủy đơn hàng và hoàn lại số lượng vào kho.",
            "success",
        )

    return redirect(url_for("admin.admin" if g.user["is_admin"] else "main.orders"))


@main_bp.route("/uploads/<name>")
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
        current_app.config["UPLOAD_DIR"],
        name,
        mimetype=cac_loai_anh[match.group(1)],
    )
    response.headers["X-Content-Type-Options"] = "nosniff"

    return response
