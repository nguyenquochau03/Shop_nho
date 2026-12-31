# Chợ Nhỏ: website thương mại điện tử (Flask + PostgreSQL)

## Chạy trên máy
Cần PostgreSQL với hai database: `cho_nho` (chạy web) và `cho_nho_test` (chạy test).

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env             # rồi điền mật khẩu và SECRET_KEY
flask --app app db upgrade       # tạo bảng
flask --app app seed             # sản phẩm mẫu (nếu muốn)
flask --app app create-admin admin@example.com
flask --app app run --debug
```
Mở http://127.0.0.1:5000.

## Chuyển dữ liệu từ bản SQLite cũ
Sau `db upgrade` và trước `seed`:
```bash
python -m scripts.chuyen_du_lieu_sqlite shop.db
```

## Kiểm thử
`pytest -rs`. Test **xóa sạch** dữ liệu trong `cho_nho_test`.

## Khi đưa lên server
Đặt `SECRET_KEY`, `DATABASE_URL`, `FLASK_ENV=production`, dùng HTTPS, chạy bằng gunicorn hoặc
waitress. Nên thêm giới hạn số lần đăng nhập sai.
