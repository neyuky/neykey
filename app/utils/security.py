"""API key storage: encrypted at rest with Windows DPAPI (current user only), never logged,
config.local.json is gitignored. Env YOUTUBE_API_KEY is accepted as fallback."""
import base64, ctypes, json, os, sys
from ctypes import wintypes
from ..config import CONFIG_LOCAL

class _Blob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

def _blob(b):
    return _Blob(len(b), ctypes.cast(ctypes.create_string_buffer(b, len(b)), ctypes.POINTER(ctypes.c_char)))

def _crypt(data, protect):
    if sys.platform != "win32":
        raise OSError("DPAPI chỉ có trên Windows")
    fn = ctypes.windll.crypt32.CryptProtectData if protect else ctypes.windll.crypt32.CryptUnprotectData
    out, src = _Blob(), _blob(data)
    if not fn(ctypes.byref(src), None, None, None, None, 0, ctypes.byref(out)):
        raise OSError("DPAPI thất bại")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(out.pbData)

def _read():
    try:
        return json.loads(CONFIG_LOCAL.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}

def save_secret(name, value):
    """Mã hoá DPAPI rồi ghi vào config.local.json (giữ các bí mật khác trong file). value=None -> xoá."""
    d = _read()
    if value is None:
        d.pop(name + "_enc", None)
    else:
        d[name + "_enc"] = base64.b64encode(_crypt(value.encode(), True)).decode()
    CONFIG_LOCAL.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_LOCAL.write_text(json.dumps(d), encoding="utf-8")

def load_secret(name):
    enc = _read().get(name + "_enc")
    try:
        return _crypt(base64.b64decode(enc), False).decode() if enc else None
    except (OSError, ValueError):
        return None   # file chép từ máy/tài khoản Windows khác: không giải mã được = coi như chưa có

def save_api_key(key):
    save_secret("youtube_api_key", key.strip())

def load_api_key():
    return load_secret("youtube_api_key") or os.environ.get("YOUTUBE_API_KEY") or None

def mask(key):
    return "" if not key else key[:4] + "…" + key[-2:]
