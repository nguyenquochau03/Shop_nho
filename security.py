import secrets
from functools import wraps

from flask import abort, flash, g, redirect, request, session, url_for

from database import db


def load_user_and_check_csrf():
    session.setdefault("csrf", secrets.token_hex(16))

    if request.method == "POST" and not secrets.compare_digest(
        request.form.get("csrf", "").encode(),
        session["csrf"].encode(),
    ):
        abort(400)

    uid = session.get("uid")
    g.user = db().execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone() if uid else None


def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not g.user:
            flash("Vui lòng đăng nhập.")
            return redirect(url_for("auth.auth", mode="login"))
        return view(*args, **kwargs)

    return wrapper


def admin_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not g.user or not g.user["is_admin"]:
            abort(403)
        return view(*args, **kwargs)

    return wrapper
