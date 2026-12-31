"""Chép dữ liệu từ shop.db (SQLite) sang PostgreSQL. Chạy một lần, sau `flask db upgrade`.

python -m scripts.chuyen_du_lieu_sqlite shop.db          # chỉ chạy khi database đích trống
python -m scripts.chuyen_du_lieu_sqlite shop.db --ghi-de # XÓA dữ liệu đích rồi chép
"""

import sqlite3
import sys
from pathlib import Path

from sqlalchemy import func, select, text

from app import create_app
from extensions import db

# Thứ tự này bảo đảm khóa ngoại luôn trỏ tới dòng đã có
BANG = ["users", "products", "coupons", "orders", "order_items", "reviews"]


def chuyen(duong_dan, ghi_de=False):
    nguon = sqlite3.connect(f"file:{Path(duong_dan).resolve().as_posix()}?mode=ro", uri=True)
    nguon.row_factory = sqlite3.Row
    bang = [db.metadata.tables[ten] for ten in BANG]

    try:
        # Một transaction duy nhất: lỗi giữa chừng thì database đích giữ nguyên
        with db.engine.begin() as dich:
            if ghi_de:
                dich.execute(text(f"TRUNCATE TABLE {', '.join(BANG)} RESTART IDENTITY CASCADE"))
            elif any(dich.scalar(select(func.count()).select_from(b)) for b in bang):
                raise SystemExit("Database đích đã có dữ liệu. Thêm --ghi-de nếu muốn xóa và chép.")

            for b in bang:
                dong = [dict(d) for d in nguon.execute(f"SELECT * FROM {b.name}")]
                for d in dong:
                    for cot in ("active", "is_admin"):
                        if cot in d:
                            d[cot] = bool(d[cot])
                if dong:
                    dich.execute(b.insert(), dong)
                so_dong = dich.scalar(select(func.count()).select_from(b))
                if so_dong != len(dong):
                    raise SystemExit(f"{b.name}: lệch số dòng ({len(dong)} -> {so_dong})")
                print(f"{b.name}: {so_dong} dòng")

            # Đặt lại sequence để ID mới không trùng ID vừa chép
            for ten in ("users", "products", "orders", "reviews"):
                dich.execute(
                    text(
                        f"SELECT setval(pg_get_serial_sequence('{ten}', 'id'), "
                        f"COALESCE(MAX(id), 0) + 1, false) FROM {ten}"
                    )
                )
    finally:
        nguon.close()


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)

    with create_app().app_context():
        chuyen(sys.argv[1], "--ghi-de" in sys.argv[2:])
