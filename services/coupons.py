from datetime import date

from flask import flash, session

from database import db
from utils import vnd


class LoiMaGiamGia(ValueError):
    pass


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

    ma = conn.execute(
        "SELECT * FROM coupons WHERE code = ?",
        (code,),
    ).fetchone()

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
