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
from sqlalchemy import func

from extensions import db as orm_db
from models import Coupon, Order, OrderItem, Product, Review, User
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
        "gia-tang": (Product.price.asc(), Product.id.desc()),
        "gia-giam": (Product.price.desc(), Product.id.desc()),
    }.get(sort, (Product.id.desc(),))

    dieu_kien = [Product.active.is_(True)]

    if q:
        dieu_kien.append(
            func.fold(Product.name).like(f"%{q.casefold()}%")
        )

    if cat:
        dieu_kien.append(Product.category == cat)

    total = orm_db.session.scalar(
        orm_db.select(func.count(Product.id)).where(*dieu_kien)
    )

    per_page = 8
    total_pages = max(1, (total + per_page - 1) // per_page)

    try:
        page = int(request.args.get("page", 1))
    except (TypeError, ValueError):
        page = 1

    page = max(1, min(page, total_pages))
    offset = (page - 1) * per_page

    thong_ke_danh_gia = (
        orm_db.select(
            Review.product_id.label("product_id"),
            func.avg(Review.rating).label("avg_rating"),
            func.count(Review.id).label("n_reviews"),
        )
        .group_by(Review.product_id)
        .subquery()
    )

    rows = orm_db.session.execute(
        orm_db.select(
            Product,
            func.coalesce(thong_ke_danh_gia.c.avg_rating, 0).label(
                "avg_rating"
            ),
            func.coalesce(thong_ke_danh_gia.c.n_reviews, 0).label(
                "n_reviews"
            ),
        )
        .outerjoin(
            thong_ke_danh_gia,
            thong_ke_danh_gia.c.product_id == Product.id,
        )
        .where(*dieu_kien)
        .order_by(*order_by)
        .limit(per_page)
        .offset(offset)
    ).all()

    products = []

    for product, avg_rating, n_reviews in rows:
        product.avg_rating = avg_rating
        product.n_reviews = n_reviews
        products.append(product)

    cats = orm_db.session.execute(
        orm_db.select(Product.category)
        .where(Product.active.is_(True))
        .distinct()
        .order_by(Product.category)
    ).all()

    cats = [{"category": row[0]} for row in cats]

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

    duoc_danh_gia = (
        g.user is not None
        and da_nhan_hang(g.user["id"], pid)
    )

    reviews = orm_db.session.scalars(
        orm_db.select(Review)
        .join(User, User.id == Review.user_id)
        .where(Review.product_id == pid)
        .order_by(Review.created.desc(), Review.id.desc())
    ).all()

    for review in reviews:
        email = review.user.email
        vi_tri_at = email.find("@")

        so_ky_tu = (
            min(2, vi_tri_at)
            if vi_tri_at > 1
            else 1
        )

        review.email_mask = email[:so_ky_tu] + "***"

    stats = orm_db.session.execute(
        orm_db.select(
            func.avg(Review.rating).label("avg_rating"),
            func.count(Review.id).label("n_reviews"),
        ).where(Review.product_id == pid)
    ).one()

    return render_template(
        "product.html",
        p=p,
        duoc_danh_gia=duoc_danh_gia,
        reviews=reviews,
        avg_rating=stats.avg_rating or 0,
        n_reviews=stats.n_reviews,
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

    uid = g.user["id"]

    if not da_nhan_hang(uid, pid):
        flash("Bạn cần nhận hàng thành công mới được đánh giá.", "error")
        return redirect(url_for("main.product", pid=pid))

    review = orm_db.session.scalar(
        orm_db.select(Review).where(
            Review.product_id == pid,
            Review.user_id == uid,
        )
    )

    if review:
        review.rating = rating
        review.comment = comment
    else:
        review = Review(
            product_id=pid,
            user_id=uid,
            rating=rating,
            comment=comment,
        )
        orm_db.session.add(review)

    orm_db.session.commit()

    flash("Đánh giá sản phẩm thành công.")
    return redirect(url_for("main.product", pid=pid))

@main_bp.post("/reviews/<int:rid>/delete")
@login_required
def delete_review(rid):
    review = orm_db.session.get(Review, rid)

    if not review:
        abort(404)

    if review.user_id != g.user["id"] and not g.user["is_admin"]:
        abort(403)

    pid = review.product_id

    orm_db.session.delete(review)
    orm_db.session.commit()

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

    # cart_items() đã truy vấn ORM và mở transaction đọc; kết thúc nó
    # trước khi bắt đầu transaction ghi đơn hàng.
    orm_db.session.rollback()

    try:
        # Bắt đầu một transaction duy nhất cho toàn bộ đơn hàng.
        with orm_db.session.begin():
            if code:
                ma, ly_do = kiem_tra_ma(code, total)

                if not ma:
                    raise LoiMaGiamGia(
                        f"Mã giảm giá không hợp lệ: {ly_do}"
                    )

                coupon_code = ma.code
                discount = tinh_giam_gia(ma.kind, ma.value, total)

                # UPDATE có điều kiện để tránh vượt quá giới hạn lượt dùng.
                result = orm_db.session.execute(
                    orm_db.update(type(ma))
                    .where(
                        type(ma).code == coupon_code,
                        type(ma).active.is_(True),
                        orm_db.or_(
                            type(ma).max_uses.is_(None),
                            type(ma).used < type(ma).max_uses,
                        ),
                        orm_db.or_(
                            type(ma).expires.is_(None),
                            type(ma).expires >= date.today().isoformat(),
                        ),
                    )
                    .values(used=type(ma).used + 1)
                )

                if result.rowcount != 1:
                    raise LoiMaGiamGia(
                        "Mã giảm giá vừa hết lượt sử dụng. "
                        "Vui lòng kiểm tra lại."
                    )

            order = Order(
                user_id=g.user.id,
                name=info[0],
                phone=info[1],
                address=info[2],
                total=total - discount,
                discount=discount,
                coupon_code=coupon_code,
            )

            orm_db.session.add(order)
            orm_db.session.flush()

            for product, qty in items:
                result = orm_db.session.execute(
                    orm_db.update(Product)
                    .where(
                        Product.id == product.id,
                        Product.stock >= qty,
                    )
                    .values(stock=Product.stock - qty)
                )

                if result.rowcount != 1:
                    raise ValueError(
                        f"Sản phẩm {product.name} không đủ hàng."
                    )

                orm_db.session.add(
                    OrderItem(
                        order_id=order.id,
                        product_id=product.id,
                        qty=qty,
                        price=product.price,
                    )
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
        orders=fetch_orders(user_id=g.user["id"]),
    )



@main_bp.post("/orders/<int:oid>/cancel")
@login_required
def cancel_order(oid):
    uid = g.user["id"]
    is_admin = g.user["is_admin"]

    # Kết thúc transaction đọc trước khi bắt đầu transaction ghi.
    orm_db.session.rollback()

    try:
        with orm_db.session.begin():
            don = orm_db.session.scalar(
                orm_db.select(Order).where(
                    Order.id == oid,
                    Order.status == "Chờ xử lý",
                    orm_db.or_(
                        Order.user_id == uid,
                        is_admin,
                    ),
                )
            )

            if not don:
                raise ValueError("Không thể hủy đơn hàng này.")

            coupon_code = don.coupon_code

            # Chỉ cập nhật nếu đơn vẫn đang chờ xử lý.
            result = orm_db.session.execute(
                orm_db.update(Order)
                .where(
                    Order.id == oid,
                    Order.status == "Chờ xử lý",
                    orm_db.or_(
                        Order.user_id == uid,
                        is_admin,
                    ),
                )
                .values(status="Đã hủy")
            )

            if result.rowcount != 1:
                raise ValueError("Không thể hủy đơn hàng này.")

            # Lấy các sản phẩm trong đơn để hoàn lại tồn kho.
            lines = orm_db.session.execute(
                orm_db.select(
                    OrderItem.product_id,
                    OrderItem.qty,
                ).where(OrderItem.order_id == oid)
            ).all()

            for product_id, qty in lines:
                orm_db.session.execute(
                    orm_db.update(Product)
                    .where(Product.id == product_id)
                    .values(stock=Product.stock + qty)
                )

            # Hoàn lại lượt sử dụng mã giảm giá.
            if coupon_code:
                orm_db.session.execute(
                    orm_db.update(Coupon)
                    .where(
                        Coupon.code == coupon_code,
                        Coupon.used > 0,
                    )
                    .values(used=Coupon.used - 1)
                )

    except ValueError as e:
        flash(str(e), "danger")
    else:
        flash(
            "Đã hủy đơn hàng và hoàn lại số lượng vào kho.",
            "success",
        )

    return redirect(
        url_for("admin.admin" if is_admin else "main.orders")
    )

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
