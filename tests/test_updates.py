import pytest, requests
from app.providers import updates
from app.utils.errors import NoNetwork

class R:
    def __init__(self, code, j=None): self.status_code, self._j = code, j
    def json(self): return self._j

def fake(monkeypatch, resp):
    def get(url, timeout, headers):
        assert "api.github.com/repos/neyuky/neykey/releases/latest" in url
        if isinstance(resp, Exception): raise resp
        return resp
    monkeypatch.setattr(updates.requests, "get", get)

def test_newer_release_is_reported(monkeypatch):
    monkeypatch.setattr(updates, "APP_VERSION", "1.1.0")
    fake(monkeypatch, R(200, {"tag_name": "v1.10.0", "html_url": "https://github.com/neyuky/neykey/releases/tag/v1.10.0", "body": "x"}))
    assert updates.latest()["version"] == "1.10.0"          # so theo số, không theo chữ ("1.10" > "1.9")

def test_same_older_or_no_release_is_quiet(monkeypatch):
    monkeypatch.setattr(updates, "APP_VERSION", "1.1.0")
    for resp in (R(200, {"tag_name": "v1.1.0"}), R(200, {"tag_name": "v1.0.9"}), R(200, {"tag_name": "beta"}), R(404)):
        fake(monkeypatch, resp)
        assert updates.latest() is None

def test_offline_raises_no_network(monkeypatch):
    fake(monkeypatch, requests.ConnectionError())
    with pytest.raises(NoNetwork):
        updates.latest()


def test_background_run_reports_only_new_alerts(tmp_path, monkeypatch):
    from app import background
    from app.database import connect
    from app.models import profile as prm
    from app.tracking import tracker
    from app.utils.errors import QuotaExhausted
    con = connect(tmp_path / "t.db")
    a, b = prm.create(con, "Kênh A", "vi", "VN"), prm.create(con, "Kênh B", "vi", "VN")
    con.execute("INSERT INTO alerts(profile_id,type,message,created_at) VALUES(?,?,?,?)", (a.id, "x", "cũ", "2026-01-01")); con.commit()
    def upd(pid, con):
        if pid == a.id:
            raise QuotaExhausted("hết quota")        # profile A lỗi: profile B vẫn chạy
        con.execute("INSERT INTO alerts(profile_id,type,message,created_at) VALUES(?,?,?,?)", (pid, "stage", "từ X bắt đầu lên", "2026-12-14"))
    monkeypatch.setattr(tracker, "update_watchlist", upd)
    assert background.run_all(con) == [("Kênh B", "từ X bắt đầu lên")]

def test_task_xml_points_to_app_with_background_flag():
    from app import background
    x = background._xml(9)
    assert "--background" in x and "<StartWhenAvailable>true" in x and "T09:00:00" in x and "InteractiveToken" in x
