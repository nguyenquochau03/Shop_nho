from datetime import date

import click
from sqlalchemy.exc import IntegrityError
from werkzeug.security import generate_password_hash

from extensions import db
from models import Coupon, Product, User

SAN_PHAM_MAU = [
    ("Áo thun cotton", "Thời trang", 149000, 50, "Cotton 100%, thoáng mát."),
    ("Tai nghe Bluetooth", "Điện tử", 590000, 20, "Pin 24 giờ, chống ồn."),
    ("Bình giữ nhiệt 500ml", "Gia dụng", 220000, 35, "Inox 304, giữ nóng 12 giờ."),
    ("Balo laptop", "Thời trang", 450000, 15, "Chống nước, vừa laptop 15,6 inch."),
]


def them_san_pham_mau():
    """Thêm sản phẩm mẫu nếu bảng còn trống. Trả về số sản phẩm đã thêm."""
    if db.session.scalar(db.select(Product.id).limit(1)) is not None:
        return 0

    cot = ("name", "category", "price", "stock", "description")
    db.session.add_all(Product(**dict(zip(cot, dong, strict=True))) for dong in SAN_PHAM_MAU)
    db.session.commit()
    return len(SAN_PHAM_MAU)


@click.command("seed")
def seed():
    click.echo(f"Đã thêm {them_san_pham_mau()} sản phẩm mẫu.")


@click.command("create-admin")
@click.argument("email")
@click.password_option()
def create_admin(email, password):
    email = email.strip().lower()

    user = db.session.scalar(db.select(User).where(User.email == email))

    if user:
        user.password = generate_password_hash(password)
        user.is_admin = True
    else:
        user = User(
            email=email,
            password=generate_password_hash(password),
            is_admin=True,
        )
        db.session.add(user)

    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise click.ClickException("Không thể tạo hoặc cập nhật tài khoản quản trị.") from None

    click.echo("Đã tạo tài khoản quản trị.")


@click.command("create-coupon")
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

    coupon = Coupon(
        code=code,
        kind=kind,
        value=value,
        min_total=min_total,
        max_uses=max_uses,
        expires=expires,
    )

    db.session.add(coupon)

    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise click.ClickException("Mã đã tồn tại hoặc dữ liệu không hợp lệ.") from None

    click.echo(f"Đã tạo mã giảm giá {code}.")


def register_commands(app):
    app.cli.add_command(seed)
    app.cli.add_command(create_admin)
    app.cli.add_command(create_coupon)
