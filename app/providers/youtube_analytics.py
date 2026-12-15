"""Đăng nhập kênh (OAuth 2.0 cho app desktop: loopback 127.0.0.1 + PKCE) và YouTube Analytics API v2 (chỉ đọc).
Lấy được: thời gian xem, thời lượng xem TB, % xem, sub tăng/giảm, nguồn lượt xem, theo ngày / theo video.
KHÔNG có ở API này: lượt hiển thị thumbnail + CTR (chỉ ở YouTube Reporting API dạng báo cáo hằng ngày, trễ ~2 ngày).
Client: mặc định dùng client 'NeyKey' gắn sẵn (_default_client.py); người dùng có thể chọn client riêng tạo trong Google Cloud của họ.
Mỗi phiên (refresh token) nhớ client đã cấp nó: đổi client không làm hỏng kênh đã đăng nhập. Token mã hoá DPAPI, không ghi log."""
import base64, hashlib, http.server, json, secrets, threading, urllib.parse, webbrowser
from datetime import date, timedelta
import requests
from ..config import load_settings, save_settings
from ..i18n import _
from ..utils import security
from ..utils.errors import NeyKeyError, NoNetwork

AUTH = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN = "https://oauth2.googleapis.com/token"
REVOKE = "https://oauth2.googleapis.com/revoke"
REPORTS = "https://youtubeanalytics.googleapis.com/v2/reports"
SCOPES = "https://www.googleapis.com/auth/yt-analytics.readonly https://www.googleapis.com/auth/youtube.readonly"
LOGIN_TIMEOUT_S = 300

last_title = {}   # tên kênh vừa cấp quyền, để báo khi chọn nhầm kênh


class NotSignedIn(NeyKeyError):
    pass

try:
    from ._default_client import CLIENT_ID as _BID, CLIENT_SECRET as _BSEC
    BUILTIN = (_BID, _BSEC)
except ImportError:   # build từ mã nguồn không kèm client: chỉ còn chế độ client riêng
    BUILTIN = None

def own_client():
    cid, sec = security.load_secret("oauth_client_id"), security.load_secret("oauth_client_secret")
    return (cid, sec) if cid and sec else None

def mode():
    """'builtin' (client gắn sẵn) hoặc 'own' (client riêng của người dùng)."""
    return "own" if load_settings().get("oauth_mode") == "own" or not BUILTIN else "builtin"

def set_mode(m):
    save_settings({**load_settings(), "oauth_mode": m})

def client():
    """Client dùng cho LẦN ĐĂNG NHẬP MỚI. None = chọn client riêng mà chưa nhập."""
    return own_client() if mode() == "own" else BUILTIN

def check_client(cid, sec):
    """Hỏi Google client này có thật không, không cần người dùng bấm gì: đổi 1 mã giả.
    Client đúng -> Google chê mã (invalid_grant); client sai -> invalid_client."""
    try:
        r = requests.post(TOKEN, data={"code": "neykey-check", "client_id": cid, "client_secret": sec, "redirect_uri": "http://127.0.0.1:1/",
                                       "grant_type": "authorization_code"}, timeout=15)
    except requests.RequestException:
        raise NoNetwork(_("Không kết nối được Google (mất mạng?)."))
    err = (r.json() if r.headers.get("content-type", "").startswith("application/json") else {}).get("error")
    if err in ("invalid_client", "unauthorized_client"):
        raise NeyKeyError(_("Google không nhận Client ID / secret này. Kiểm tra copy đủ, đúng project, và client loại 'Desktop app'."))
    if err not in ("invalid_grant", "invalid_request"):
        raise NeyKeyError(_("Google trả lời lạ khi kiểm tra client: {e}", e=err or r.status_code))

def save_client(cid, sec, check=True):
    """Lưu client riêng (mã hoá) và chuyển sang dùng nó. -> True nếu đã kiểm tra được với Google."""
    cid, sec = cid.strip(), sec.strip()
    if not cid.endswith(".apps.googleusercontent.com") or not sec:
        raise NeyKeyError(_("Client ID phải có đuôi .apps.googleusercontent.com, và cần cả Client secret."))
    checked = False
    if check:
        try:
            check_client(cid, sec); checked = True
        except NoNetwork:
            pass   # mất mạng: vẫn lưu, lúc đăng nhập Google sẽ báo nếu sai
    security.save_secret("oauth_client_id", cid)
    security.save_secret("oauth_client_secret", sec)
    set_mode("own")
    return checked

def remove_own_client():
    security.save_secret("oauth_client_id", None)
    security.save_secret("oauth_client_secret", None)
    set_mode("builtin")

def read_client_file(path):
    """File JSON 'Download JSON' của Google Cloud -> (client_id, client_secret)."""
    try:
        j = json.loads(open(path, encoding="utf-8").read())
    except (OSError, ValueError):
        raise NeyKeyError(_("Không đọc được file JSON này."))
    if "web" in j and "installed" not in j:
        raise NeyKeyError(_("File này là client loại 'Web application'. NeyKey cần loại 'Desktop app': tạo client mới, chọn Desktop app."))
    c = j.get("installed") or {}
    if not c.get("client_id") or not c.get("client_secret"):
        raise NeyKeyError(_("File JSON không có client_id / client_secret (tải đúng file ở trang Clients chưa?)."))
    return c["client_id"], c["client_secret"]

def _tok_name(channel_id):
    return "oauth_refresh_" + channel_id

def signed_in(channel_id):
    return bool(channel_id and security.load_secret(_tok_name(channel_id)))

def _token(channel_id):
    """-> (refresh token, client_id đã cấp nó)."""
    raw = security.load_secret(_tok_name(channel_id))
    if not raw:
        return None, None
    try:
        d = json.loads(raw)
        return d["rt"], d["cid"]
    except (ValueError, KeyError, TypeError):   # phiên lưu trước khi có client gắn sẵn: do client riêng cấp
        return raw, (own_client() or (None,))[0]

def _secret_for(cid):
    return next((c for c in (BUILTIN, own_client()) if c and c[0] == cid), None)

def token_client(channel_id):
    """'builtin' / 'own' / None: phiên của kênh này do client nào cấp (để Cài đặt + tab Kênh nói rõ)."""
    cid = _token(channel_id)[1]
    return None if not cid else "builtin" if BUILTIN and cid == BUILTIN[0] else "own"

def _post(data):
    try:
        r = requests.post(TOKEN, data=data, timeout=15)
    except requests.RequestException:
        raise NoNetwork(_("Không kết nối được Google (mất mạng?)."))
    j = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
    if r.status_code != 200:
        if j.get("error") == "invalid_grant":
            raise NotSignedIn(_("Phiên đăng nhập kênh đã hết hạn hoặc bị thu hồi. Bấm Đăng nhập kênh lại."))
        if j.get("error") in ("invalid_client", "unauthorized_client"):
            raise NeyKeyError(_("Client ID / secret sai (Cài đặt → Đăng nhập kênh). Kiểm tra đã chọn loại 'Desktop app'."))
        raise NeyKeyError(_("Google từ chối đăng nhập: {e}", e=j.get("error_description") or j.get("error") or r.status_code))
    return j

def _wait_for_code(state):
    """Mở trình duyệt tới trang đăng nhập Google; nhận mã trả về ở http://127.0.0.1:<cổng ngẫu nhiên>/ (chỉ máy này)."""
    got = {}
    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if q.get("state", [None])[0] != state:   # chặn yêu cầu không phải từ lần đăng nhập này
                self.send_response(400); self.end_headers(); return
            got.update({k: v[0] for k, v in q.items()})
            ok = "code" in got
            body = ("<h2>NeyKey: " + ("đã đăng nhập kênh ✓ Quay lại app." if ok else "chưa đăng nhập (" + got.get("error", "?") + ").") + "</h2>")
            self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8"); self.end_headers()
            self.wfile.write(body.encode())
            threading.Thread(target=srv.shutdown, daemon=True).start()
        def log_message(self, *a):
            pass   # không ghi mã đăng nhập ra log
    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    timer = threading.Timer(LOGIN_TIMEOUT_S, srv.shutdown)
    timer.start()
    return srv, got, timer

def login(open_url=webbrowser.open):
    """-> channel_id của kênh vừa cấp quyền. Chạy ở luồng nền (chờ người dùng bấm trên trình duyệt, tối đa 5 phút)."""
    c = client()
    if not c:
        raise NeyKeyError(_("Đang chọn 'OAuth client riêng' mà chưa nhập client. Vào Cài đặt → Đăng nhập kênh: nhập client, hoặc chọn 'Client có sẵn của NeyKey'."))
    verifier, state = secrets.token_urlsafe(64), secrets.token_urlsafe(24)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    srv, got, timer = _wait_for_code(state)
    redirect = f"http://127.0.0.1:{srv.server_address[1]}/"
    open_url(AUTH + "?" + urllib.parse.urlencode({"client_id": c[0], "redirect_uri": redirect, "response_type": "code", "scope": SCOPES,
                                                  "code_challenge": challenge, "code_challenge_method": "S256", "state": state,
                                                  "access_type": "offline", "prompt": "consent"}))
    try:
        srv.serve_forever()
    finally:
        timer.cancel(); srv.server_close()
    if "code" not in got:
        raise NeyKeyError(_("Chưa đăng nhập kênh: {e}", e=got.get("error", _("quá 5 phút không thấy trả lời"))))
    t = _post({"code": got["code"], "client_id": c[0], "client_secret": c[1], "redirect_uri": redirect,
               "grant_type": "authorization_code", "code_verifier": verifier})
    if "refresh_token" not in t:
        raise NeyKeyError(_("Google không trả refresh token. Vào myaccount.google.com/permissions gỡ quyền NeyKey rồi đăng nhập lại."))
    r = requests.get("https://www.googleapis.com/youtube/v3/channels", params={"part": "id,snippet", "mine": "true"},
                     headers={"Authorization": "Bearer " + t["access_token"]}, timeout=15)
    items = r.json().get("items") if r.status_code == 200 else None
    if not items:
        raise NeyKeyError(_("Tài khoản vừa đăng nhập không có kênh YouTube (chọn đúng kênh ở bước chọn tài khoản)."))
    cid = items[0]["id"]
    last_title[cid] = items[0].get("snippet", {}).get("title", cid)
    security.save_secret(_tok_name(cid), json.dumps({"rt": t["refresh_token"], "cid": c[0]}))
    _cache[cid] = t["access_token"]
    return cid

def logout(channel_id):
    tok = _token(channel_id)[0]
    security.save_secret(_tok_name(channel_id), None)
    _cache.pop(channel_id, None)
    if tok:
        try:
            requests.post(REVOKE, data={"token": tok}, timeout=10)   # thu hồi phía Google; mất mạng thì vẫn đã xoá ở máy
        except requests.RequestException:
            pass

_cache = {}   # channel_id -> access token (sống 1 giờ, chỉ trong RAM)

def _access(channel_id, renew=False):
    if channel_id in _cache and not renew:
        return _cache[channel_id]
    rt, cid = _token(channel_id)
    if not rt:
        raise NotSignedIn(_("Chưa đăng nhập kênh."))
    c = _secret_for(cid)
    if not c:   # đã xoá client riêng đã cấp phiên này: không xoá token, nhập lại client là chạy lại
        raise NotSignedIn(_("Phiên đăng nhập của kênh này do OAuth client riêng cấp, mà client đó đã bị xoá. Bấm Đăng nhập kênh lại."))
    try:
        t = _post({"refresh_token": rt, "client_id": c[0], "client_secret": c[1], "grant_type": "refresh_token"})
    except NotSignedIn:
        security.save_secret(_tok_name(channel_id), None)   # token chết: xoá để UI hiện 'chưa đăng nhập'
        raise
    _cache[channel_id] = t["access_token"]
    return t["access_token"]

def report(channel_id, **params):
    """1 lần gọi Analytics. -> list dict theo tên cột. (Quota Analytics riêng, không trừ 10.000 của Data API.)"""
    for renew in (False, True):
        try:
            r = requests.get(REPORTS, params={"ids": "channel==MINE", **params},
                             headers={"Authorization": "Bearer " + _access(channel_id, renew)}, timeout=20)
        except requests.RequestException:
            raise NoNetwork(_("Không kết nối được YouTube Analytics (mất mạng?)."))
        if r.status_code != 401:
            break
    j = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
    if r.status_code != 200:
        e = (j.get("error") or {})
        if r.status_code == 403 and ("accessNotConfigured" in json.dumps(e) or "has not been used" in e.get("message", "")):
            raise NeyKeyError(_("Project chưa bật YouTube Analytics API (bước 1 ở Cài đặt → Đăng nhập kênh)."))
        raise NeyKeyError(_("YouTube Analytics lỗi {c}: {m}", c=r.status_code, m=(e.get("message") or "")[:120]))
    cols = [h["name"] for h in j.get("columnHeaders", [])]
    return [dict(zip(cols, row)) for row in j.get("rows") or []]

def fetch(channel_id, days=28, today=None):
    """Gói số liệu cho tab Kênh: tổng N ngày, theo ngày, nguồn lượt xem, theo video (từ lúc đăng). ~5 lần gọi."""
    end = (today or date.today()) - timedelta(days=1)   # số của hôm nay chưa có; Analytics trễ 1–2 ngày
    start = end - timedelta(days=days - 1)
    rng = {"startDate": start.isoformat(), "endDate": end.isoformat()}
    base = "views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,subscribersGained,subscribersLost"
    out = {"start": rng["startDate"], "end": rng["endDate"],
           "total": (report(channel_id, metrics=base, **rng) or [{}])[0],
           "daily": report(channel_id, metrics="views,estimatedMinutesWatched,subscribersGained,subscribersLost", dimensions="day", sort="day", **rng),
           "traffic": report(channel_id, metrics="views,estimatedMinutesWatched", dimensions="insightTrafficSourceType", sort="-views", **rng),
           "videos": report(channel_id, metrics="views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,subscribersGained",
                            dimensions="video", sort="-views", maxResults=200, startDate="2005-04-23", endDate=rng["endDate"])}
    try:   # Shorts vs video dài: YouTube tự phân loại (chính xác hơn đoán theo độ dài, vì Shorts dài tới 3 phút)
        out["by_type"] = report(channel_id, metrics=base, dimensions="creatorContentType", **rng)
        life = dict(metrics="views", dimensions="video", sort="-views", maxResults=200, startDate="2005-04-23", endDate=rng["endDate"])
        # shortcut: chỉ 200 video nhiều view nhất mỗi loại có nhãn, còn lại đoán theo độ dài; kênh > 200 video thì cần phân trang
        out["types"] = {r["video"]: "long" for r in report(channel_id, filters="creatorContentType==videoOnDemand", **life)}
        out["types"].update({r["video"]: "shorts" for r in report(channel_id, filters="creatorContentType==shorts", **life)})
    except NeyKeyError:
        out["by_type"], out["types"] = None, {}
    try:   # engagedViews (≈ 'lượt xem có chủ đích' của vidIQ) mới có; API cũ/kênh không hỗ trợ thì bỏ qua
        out["total"]["engagedViews"] = (report(channel_id, metrics="engagedViews", **rng) or [{}])[0].get("engagedViews")
    except NeyKeyError:
        out["total"]["engagedViews"] = None
    return out
