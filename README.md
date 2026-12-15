# Chợ Nhỏ: website thương mại điện tử (Flask + SQLite)

## Chạy trên máy
```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
flask --app app create-admin admin@example.com
flask --app app run --debug
```
Mở http://127.0.0.1:5000. File `shop.db` và dữ liệu mẫu được tạo tự động.

## Cấu trúc
- `app.py`: database, giỏ hàng, đặt hàng, đăng nhập, quản trị
- `templates/`: giao diện HTML (Jinja)
- `static/style.css`: kiểu dáng

## Khi đưa lên server
Đặt biến môi trường `SECRET_KEY`, bật `SESSION_COOKIE_SECURE` và HTTPS, không dùng `--debug`,
chạy bằng gunicorn hoặc waitress. Nên thêm giới hạn số lần đăng nhập sai.
