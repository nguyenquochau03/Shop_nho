import sqlite3

from flask import current_app, g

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


def db():
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
        # LIKE của SQLite không phân biệt hoa/thường được với tiếng Việt
        g.db.create_function("fold", 1, str.casefold)
    return g.db


def close_db(_):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def init_db():
    conn = sqlite3.connect(current_app.config["DATABASE"])
    conn.execute("PRAGMA foreign_keys = ON")

    try:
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
    finally:
        conn.close()


def init_database(app):
    app.teardown_appcontext(close_db)
