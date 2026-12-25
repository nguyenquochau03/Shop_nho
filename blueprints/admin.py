
import re
from pathlib import Path

from flask import (
    Blueprint,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)

from constants import STATUSES
from extensions import db as orm_db
from models import Order, Product
from security import admin_required
from services.orders import fetch_orders
from services.products import get_product
from services.stats import thong_ke
from services.uploads import luu_anh

admin_bp = Blueprint("admin", __name__)


@admin_bp.route("/admin")
@admin_required
def admin():
    products = orm_db.session.scalars(
        orm_db.select(Product)
        .where(Product.active.is_(True))
        .order_by(Product.id.desc())
    ).all()

    return render_template(
        "admin.html",
        products=products,
        orders=fetch_orders(),
        statuses=STATUSES,
    )


@admin_bp.route("/admin/product/new", methods=["GET", "POST"])
@admin_bp.route("/admin/product/<int:pid>", methods=["GET", "POST"])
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
        image = f.get("image", "").strip()

        if image_file and image_file.filename:
            try:
                anh_moi = luu_anh(image_file)
                image = anh_moi
            except ValueError as e:
                flash(str(e), "danger")
                return render_template("product_form.html", p=p, form_data=f), 400

        values = {
            "name": name,
            "category": category,
            "price": max(f.get("price", 0, type=int), 0),
            "stock": max(f.get("stock", 0, type=int), 0),
            "image": image,
            "description": f.get("description", "").strip(),
        }

        anh_cu = p.image if p else ""

        try:
            if p:
                for key, value in values.items():
                    setattr(p, key, value)
            else:
                orm_db.session.add(Product(**values))

            orm_db.session.commit()
        except Exception:
            orm_db.session.rollback()

            if anh_moi:
                (
                    Path(current_app.config["UPLOAD_DIR"])
                    / Path(anh_moi).name
                ).unlink(missing_ok=True)

            raise

        if anh_cu.startswith("/uploads/") and image != anh_cu:
            ten_cu = anh_cu.removeprefix("/uploads/")

            if re.fullmatch(r"[0-9a-f]{32}\.(png|jpg|gif|webp)", ten_cu):
                (
                    Path(current_app.config["UPLOAD_DIR"]) / ten_cu
                ).unlink(missing_ok=True)

        flash(
            "Cập nhật sản phẩm thành công." if p else "Thêm sản phẩm thành công.",
            "success",
        )
        return redirect(url_for("admin.admin"))

    return render_template("product_form.html", p=p, form_data={})


@admin_bp.route("/admin/hidden-products")
@admin_required
def hidden_products():
    products = orm_db.session.scalars(
        orm_db.select(Product)
        .where(Product.active.is_(False))
        .order_by(Product.id.desc())
    ).all()

    return render_template("hidden_products.html", products=products)


@admin_bp.post("/admin/product/<int:pid>/restore")
@admin_required
def restore_product(pid):
    product = orm_db.session.scalar(
        orm_db.select(Product).where(
            Product.id == pid,
            Product.active.is_(False),
        )
    )

    if product:
        product.active = True
        orm_db.session.commit()
        flash("Đã khôi phục sản phẩm thành công.", "success")
    else:
        flash(
            "Sản phẩm không tồn tại hoặc đã được khôi phục.",
            "danger",
        )

    return redirect(url_for("admin.hidden_products"))


@admin_bp.post("/admin/product/<int:pid>/delete")
@admin_required
def delete_product(pid):
    product = orm_db.session.get(Product, pid)

    if product:
        product.active = False
        orm_db.session.commit()

    return redirect(url_for("admin.admin"))


@admin_bp.post("/admin/order/<int:oid>")
@admin_required
def order_status(oid):
    status = request.form.get("status")

    if status in STATUSES:
        order = orm_db.session.get(Order, oid)

        if order:
            order.status = status
            orm_db.session.commit()

    return redirect(url_for("admin.admin"))


@admin_bp.get("/admin/stats")
@admin_required
def admin_stats():
    days = request.args.get("days", 30, type=int)

    if days not in (7, 30, 90):
        days = 30

    stats = thong_ke(days)

    return render_template(
        "stats.html",
        stats=stats,
        days=days,
    )
