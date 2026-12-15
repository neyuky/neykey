import base64, hashlib, threading, urllib.parse, urllib.request
import pytest
from app.database import connect
from app.models import profile
from app.providers import youtube_analytics as ya, youtube_api
from app.tracking import channel
from app.utils import security
from app.utils.errors import NeyKeyError

CID = "123-abc.apps.googleusercontent.com"
CH = "UC" + "a" * 22
BUILT = ("999-built.apps.googleusercontent.com", "built-secret")

class R:
    def __init__(self, code, j):
        self.status_code, self._j, self.headers = code, j, {"content-type": "application/json"}
    def json(self):
        return self._j

@pytest.fixture
def cfg(tmp_path, monkeypatch):
    f = tmp_path / "config.local.json"
    monkeypatch.setattr(security, "CONFIG_LOCAL", f)
    import app.config
    monkeypatch.setattr(app.config, "SETTINGS_FILE", tmp_path / "settings.json")   # chế độ client không đụng settings thật
    monkeypatch.setattr(ya, "BUILTIN", BUILT)
    monkeypatch.setattr(ya, "check_client", lambda cid, sec: None)              # kiểm tra với Google: test riêng bên dưới
    ya._cache.clear()
    return f

def test_secrets_merge_and_are_encrypted(cfg):
    security.save_api_key("AIzaKEY123")
    ya.save_client(CID, "s3cret")
    security.save_secret("oauth_refresh_x", "rt-plain")
    assert security.load_api_key() == "AIzaKEY123" and ya.client() == (CID, "s3cret")    # lưu bí mật mới không làm mất API key
    raw = cfg.read_text()
    assert "s3cret" not in raw and "rt-plain" not in raw and "AIzaKEY123" not in raw      # mã hoá DPAPI, không để chữ thường
    security.save_secret("oauth_refresh_x", None)
    assert security.load_secret("oauth_refresh_x") is None and security.load_api_key() == "AIzaKEY123"
    with pytest.raises(NeyKeyError):
        ya.save_client("not-a-client-id", "x")

def _browser(state_override=None, error=None):
    """Giả trình duyệt: đọc URL đăng nhập, gọi thẳng về cổng loopback như Google sẽ làm sau khi người dùng bấm Cho phép."""
    seen = {}
    def open_url(url):
        q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(url).query).items()}
        seen.update(q)
        back = {"state": state_override or q["state"], **({"error": error} if error else {"code": "CODE1"})}
        def hit():
            try:
                urllib.request.urlopen(q["redirect_uri"] + "?" + urllib.parse.urlencode(back), timeout=5).read()
            except Exception:
                pass
        threading.Thread(target=hit, daemon=True).start()
    return open_url, seen

def test_login_loopback_pkce_saves_refresh_token(cfg, monkeypatch):
    ya.save_client(CID, "s3cret")
    posts = []
    monkeypatch.setattr(ya.requests, "post", lambda url, data, timeout: (posts.append(data), R(200, {"access_token": "AT", "refresh_token": "RT"}))[1])
    monkeypatch.setattr(ya.requests, "get", lambda url, params, headers, timeout: R(200, {"items": [{"id": CH}]}))
    open_url, seen = _browser()
    assert ya.login(open_url) == CH
    assert seen["redirect_uri"].startswith("http://127.0.0.1:") and "yt-analytics.readonly" in seen["scope"] and seen["access_type"] == "offline"
    v = posts[0]["code_verifier"]
    assert seen["code_challenge"] == base64.urlsafe_b64encode(hashlib.sha256(v.encode()).digest()).rstrip(b"=").decode()
    assert posts[0]["code"] == "CODE1" and posts[0]["redirect_uri"] == seen["redirect_uri"]
    import json
    assert ya.signed_in(CH) and json.loads(security.load_secret("oauth_refresh_" + CH)) == {"rt": "RT", "cid": CID}   # phiên nhớ client đã cấp nó
    assert ya.token_client(CH) == "own"

def test_login_rejects_denied_consent(cfg, monkeypatch):
    ya.save_client(CID, "s3cret")
    monkeypatch.setattr(ya.requests, "post", lambda *a, **k: pytest.fail("không được đổi mã khi người dùng từ chối"))
    open_url, _seen = _browser(error="access_denied")
    with pytest.raises(NeyKeyError, match="access_denied"):
        ya.login(open_url)
    assert not ya.signed_in(CH)

def test_login_ignores_wrong_state(cfg, monkeypatch):
    ya.save_client(CID, "s3cret")
    monkeypatch.setattr(ya, "LOGIN_TIMEOUT_S", 1.5)
    open_url, _seen = _browser(state_override="forged")
    with pytest.raises(NeyKeyError):                        # yêu cầu giả (state sai) bị bỏ, hết giờ chờ -> chưa đăng nhập
        ya.login(open_url)

def test_report_refreshes_expired_token_and_drops_revoked_one(cfg, monkeypatch):
    ya.save_client(CID, "s3cret")
    security.save_secret("oauth_refresh_" + CH, "RT")
    gets = []
    def get(url, params, headers, timeout):
        gets.append(headers["Authorization"])
        return R(401, {}) if len(gets) == 1 else R(200, {"columnHeaders": [{"name": "day"}, {"name": "views"}], "rows": [["2026-12-01", 5]]})
    monkeypatch.setattr(ya.requests, "get", get)
    tokens = iter(["AT1", "AT2"])
    monkeypatch.setattr(ya.requests, "post", lambda url, data, timeout: R(200, {"access_token": next(tokens)}))
    assert ya.report(CH, metrics="views", dimensions="day") == [{"day": "2026-12-01", "views": 5}]
    assert gets == ["Bearer AT1", "Bearer AT2"]               # 401 -> làm mới token 1 lần rồi gọi lại
    ya._cache.clear()
    monkeypatch.setattr(ya.requests, "post", lambda url, data, timeout: R(400, {"error": "invalid_grant"}))
    with pytest.raises(ya.NotSignedIn):
        ya.report(CH, metrics="views")
    assert not ya.signed_in(CH)                              # token bị thu hồi: xoá, UI hiện 'chưa đăng nhập'

def test_sync_stores_analytics_and_merges_per_video(cfg, tmp_path, monkeypatch):
    con = connect(tmp_path / "t.db")
    p = profile.create(con, "Chưa Muộn", "vi", "VN")
    con.execute("UPDATE profiles SET channel_id=?", (CH,)); con.commit(); p.channel_id = CH
    vid = {"video_id": "v1", "title": "A | b", "tags": [], "views": 100, "likes": 1, "comments": 0, "duration_s": 130, "published_at": "2026-11-01T00:00:00Z"}
    monkeypatch.setattr(youtube_api, "channel_overview", lambda cid, **k: {"channel_id": CH, "title": "K", "subs": 4, "views": 100, "videos": 1, "list": [vid]})
    assert channel.sync(con, p)["analytics_error"] is None and channel.analytics(con, p) == (None, None)   # chưa đăng nhập: không gọi Analytics
    security.save_secret("oauth_refresh_" + CH, "RT")
    monkeypatch.setattr(ya, "fetch", lambda cid: {"start": "2026-11-16", "end": "2026-12-13", "total": {"views": 650}, "daily": [], "traffic": [],
                                                 "videos": [{"video": "v1", "averageViewDuration": 49, "averageViewPercentage": 37.5, "subscribersGained": 2}]})
    channel.sync(con, p)
    vids, _m = channel.videos(con, p.id)
    assert (vids[0]["avg_view_s"], vids[0]["avg_view_pct"], vids[0]["subs_gained"]) == (49, 37.5, 2)
    assert channel.analytics(con, p)[1]["total"]["views"] == 650
    def boom(cid): raise NeyKeyError("Analytics lỗi 403")
    monkeypatch.setattr(ya, "fetch", boom)
    assert channel.sync(con, p)["analytics_error"] == "Analytics lỗi 403"                  # lỗi Analytics không làm hỏng đồng bộ
    assert channel.analytics(con, p)[1]["total"]["views"] == 650                             # giữ số cũ

def test_fetch_asks_last_28_full_days_and_survives_missing_engaged_views(monkeypatch):
    from datetime import date
    calls = []
    def rep(cid, **p):
        calls.append(p)
        if p["metrics"] == "engagedViews":
            raise NeyKeyError("400 unknown metric")
        return [{"views": 1, "video": "s1" if "shorts" in p.get("filters", "") else "v1"}]
    monkeypatch.setattr(ya, "report", rep)
    out = ya.fetch(CH, today=date(2026, 12, 14))
    assert (out["start"], out["end"]) == ("2026-11-16", "2026-12-13")                    # 28 ngày, bỏ hôm nay (chưa có số)
    assert out["total"]["engagedViews"] is None
    dims = {c.get("dimensions") for c in calls}
    assert {"day", "insightTrafficSourceType", "video"} <= dims
    assert next(c for c in calls if c.get("dimensions") == "video")["maxResults"] == 200
    assert out["types"] == {"v1": "long", "s1": "shorts"} and out["by_type"] == [{"views": 1, "video": "v1"}]


def test_builtin_client_is_default_and_own_client_switches_mode(cfg):
    assert ya.mode() == "builtin" and ya.client() == BUILT                 # khách mới: không cần làm gì
    assert ya.save_client(CID, "s3cret") is True and ya.mode() == "own" and ya.client() == (CID, "s3cret")
    ya.set_mode("builtin")
    assert ya.client() == BUILT and ya.own_client() == (CID, "s3cret")     # đổi qua lại không mất client riêng
    ya.remove_own_client()
    assert ya.own_client() is None and ya.mode() == "builtin"

def test_no_builtin_client_means_own_mode_only(cfg, monkeypatch):
    monkeypatch.setattr(ya, "BUILTIN", None)
    assert ya.mode() == "own" and ya.client() is None
    with pytest.raises(NeyKeyError, match="client"):
        ya.login(lambda url: pytest.fail("không được mở trình duyệt khi chưa có client"))

def test_session_keeps_using_the_client_that_issued_it(cfg, monkeypatch):
    import json
    security.save_secret("oauth_refresh_" + CH, json.dumps({"rt": "RT", "cid": BUILT[0]}))   # đăng nhập bằng client có sẵn
    ya.save_client(CID, "s3cret")                                                          # sau đó chuyển sang client riêng
    used = []
    monkeypatch.setattr(ya.requests, "post", lambda url, data, timeout: (used.append(data["client_id"]), R(200, {"access_token": "AT"}))[1])
    assert ya._access(CH) == "AT" and used == [BUILT[0]]                                   # vẫn làm mới bằng client đã cấp phiên
    assert ya.token_client(CH) == "builtin"
    security.save_secret("oauth_refresh_" + CH, json.dumps({"rt": "RT2", "cid": CID}))     # phiên do client riêng cấp
    ya.remove_own_client(); ya._cache.clear()
    with pytest.raises(ya.NotSignedIn, match="đã bị xoá"):
        ya._access(CH)
    assert ya.signed_in(CH)                                                                # không xoá token: nhập lại client là chạy lại

def test_check_client_asks_google_without_user(monkeypatch):
    from app.utils.errors import NoNetwork
    import requests
    for err, ok in (("invalid_grant", True), ("invalid_client", False), ("unauthorized_client", False)):
        monkeypatch.setattr(ya.requests, "post", lambda url, data, timeout, e=err: R(400 if e == "invalid_grant" else 401, {"error": e}))
        if ok:
            ya.check_client(CID, "s")
        else:
            with pytest.raises(NeyKeyError, match="Desktop app"):
                ya.check_client(CID, "s")
    def offline(*a, **k): raise requests.ConnectionError()
    monkeypatch.setattr(ya.requests, "post", offline)
    with pytest.raises(NoNetwork):
        ya.check_client(CID, "s")

def test_save_client_offline_still_saves(cfg, monkeypatch):
    from app.utils.errors import NoNetwork
    def offline(cid, sec): raise NoNetwork("x")
    monkeypatch.setattr(ya, "check_client", offline)
    assert ya.save_client(CID, "s3cret") is False and ya.own_client() == (CID, "s3cret")
    def bad(cid, sec): raise NeyKeyError("Google không nhận")
    monkeypatch.setattr(ya, "check_client", bad)
    with pytest.raises(NeyKeyError):
        ya.save_client("777-x.apps.googleusercontent.com", "nope")
    assert ya.own_client() == (CID, "s3cret")                                               # client sai: không ghi đè client đang chạy

def test_read_client_file(tmp_path):
    import json
    f = tmp_path / "c.json"
    f.write_text(json.dumps({"installed": {"client_id": CID, "client_secret": "s3cret", "redirect_uris": ["http://localhost"]}}))
    assert ya.read_client_file(f) == (CID, "s3cret")
    f.write_text(json.dumps({"web": {"client_id": CID, "client_secret": "x"}}))
    with pytest.raises(NeyKeyError, match="Desktop app"):
        ya.read_client_file(f)
    f.write_text("not json")
    with pytest.raises(NeyKeyError):
        ya.read_client_file(f)
