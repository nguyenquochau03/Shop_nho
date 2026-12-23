import sqlite3
from datetime import date

import click
from werkzeug.security import generate_password_hash

from database import db


@click.command("create-admin")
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
                conn.execute(
                    "UPDATE coupons SET expires = ? WHERE code = ?",
                    (expires, code),
                )

    except sqlite3.IntegrityError:
        raise click.ClickException("Mã đã tồn tại hoặc dữ liệu không hợp lệ.") from None

    click.echo(f"Đã tạo mã giảm giá {code}.")


def register_commands(app):
    app.cli.add_command(create_admin)
    app.cli.add_command(create_coupon)
