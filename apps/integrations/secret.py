"""Mã hoá mã truy cập trước khi lưu. Khoá nằm ở file db/ketnoi.env trên máy chạy phần mềm (không đưa lên GitHub) hoặc biến CONNECT_KEY.
Mất khoá thì chỉ phải dán lại mã, không mất số liệu."""
import os

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings


def _key():
    env = os.environ.get('CONNECT_KEY')
    if env:
        return env.encode()
    path = settings.BASE_DIR / 'db' / 'ketnoi.env'
    if not path.exists():
        path.parent.mkdir(exist_ok=True)
        try:
            with open(path, 'xb') as f:
                f.write(Fernet.generate_key())
        except FileExistsError:
            pass
    return path.read_bytes().strip()


def seal(text):
    return Fernet(_key()).encrypt(text.encode()).decode()


def unseal(text):
    """Không mở được thì trả rỗng: coi như chưa có mã."""
    try:
        return Fernet(_key()).decrypt(text.encode()).decode() if text else ''
    except (InvalidToken, ValueError):
        return ''
