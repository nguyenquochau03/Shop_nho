from flask import (
    Blueprint,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from extensions import db
from models import User
from security import login_required

auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/<any(login, register):mode>", methods=["GET", "POST"])
def auth(mode):
    if request.method == "POST":
        email = request.form["email"].strip().lower()
        password = request.form["password"]

        if mode == "register":
            if len(password) < 8:
                flash("Mật khẩu cần ít nhất 8 ký tự.")
                return redirect(request.path)

            user = User(
                email=email,
                password=generate_password_hash(password),
            )

            try:
                db.session.add(user)
                db.session.commit()
            except IntegrityError:
                db.session.rollback()
                flash("Email đã được đăng ký.")
                return redirect(request.path)

        user = db.session.query(User).filter_by(email=email).first()

        if user and check_password_hash(user.password, password):
            items = session.get("cart", {})
            session.clear()
            session.update(uid=user.id, cart=items)
            return redirect(url_for("main.index"))

        flash("Sai email hoặc mật khẩu.")

    return render_template("auth.html", mode=mode)


@auth_bp.route("/account/password", methods=["GET", "POST"])
@login_required
def change_password():
    if request.method == "POST":
        old_password = request.form.get("old_password", "")
        new_password = request.form.get("new_password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not check_password_hash(g.user.password, old_password):
            flash("Mật khẩu hiện tại không chính xác.", "danger")
            return redirect(url_for("auth.change_password"))

        if len(new_password) < 8:
            flash("Mật khẩu mới phải có ít nhất 8 ký tự.", "danger")
            return redirect(url_for("auth.change_password"))

        if new_password != confirm_password:
            flash("Mật khẩu xác nhận không khớp.", "danger")
            return redirect(url_for("auth.change_password"))

        g.user.password = generate_password_hash(new_password)
        db.session.commit()

        flash("Đổi mật khẩu thành công!", "success")
        return redirect(url_for("auth.change_password"))

    return render_template("password.html")


@auth_bp.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("main.index"))
