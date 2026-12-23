import secrets
from pathlib import Path

from flask import current_app


def doan_loai_anh(data):
    """Nhận diện định dạng ảnh bằng chữ ký nhị phân."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png", "image/png"

    if data.startswith(b"\xff\xd8\xff"):
        return "jpg", "image/jpeg"

    if data.startswith((b"GIF87a", b"GIF89a")):
        return "gif", "image/gif"

    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp", "image/webp"

    raise ValueError("File tải lên không phải ảnh PNG, JPEG, GIF hoặc WEBP.")


def luu_anh(file):
    """Lưu ảnh với tên ngẫu nhiên do server tạo."""
    data = file.read()
    duoi, _ = doan_loai_anh(data)

    upload_dir = Path(current_app.config["UPLOAD_DIR"])
    upload_dir.mkdir(parents=True, exist_ok=True)

    ten_file = f"{secrets.token_hex(16)}.{duoi}"
    duong_dan = upload_dir / ten_file

    duong_dan.write_bytes(data)

    return f"/uploads/{ten_file}"
