"""Kiểm tra bản mới: hỏi GitHub Releases của repo neyuky/neykey (công khai, không cần đăng nhập, không gửi dữ liệu người dùng).
Chưa có release nào (404) = đang là bản mới nhất."""
import requests
from ..config import APP_VERSION
from ..i18n import _
from ..utils.errors import NeyKeyError, NoNetwork

RELEASES = "https://api.github.com/repos/neyuky/neykey/releases/latest"

def _ver(s):
    return tuple(int(x) for x in s.strip().lstrip("vV").split(".") if x.isdigit())

def latest():
    """-> None nếu đang là bản mới nhất, hoặc dict(version, url, notes) của bản mới hơn."""
    try:
        r = requests.get(RELEASES, timeout=8, headers={"Accept": "application/vnd.github+json"})
    except requests.RequestException as e:
        raise NoNetwork(_("Không kiểm tra được bản mới (mạng).")) from e
    if r.status_code == 404:
        return None
    if r.status_code != 200:
        raise NeyKeyError(_("GitHub trả lỗi {c} khi kiểm tra bản mới.", c=r.status_code))
    j = r.json()
    tag = j.get("tag_name") or ""
    if not _ver(tag) or _ver(tag) <= _ver(APP_VERSION):
        return None
    return {"version": tag.lstrip("vV"), "url": j.get("html_url") or "https://github.com/neyuky/neykey/releases", "notes": (j.get("body") or "")[:400]}
