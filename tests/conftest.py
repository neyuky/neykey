import pytest

@pytest.fixture(autouse=True)
def _no_trends_gap(monkeypatch):
    import app.providers.trends as tr
    monkeypatch.setattr(tr, "TRENDS_GAP", 0)   # test không chờ giãn Trends thật
    monkeypatch.setattr(tr, "_blocked_until", 0.0)   # lệnh chặn 429 của test trước không lan sang test sau
    monkeypatch.setattr(tr, "_last_call", 0.0)
    import app.providers.autocomplete as ac
    for f in ("_yt", "_google", "_bing", "_coccoc"):   # test không gọi mạng thật; test riêng tự gắn giả lập
        monkeypatch.setattr(ac, f, lambda q, hl, gl: [])
    import app.i18n as i18n
    monkeypatch.setattr(i18n, "LANG", "vi")   # test so chữ tiếng Việt, không phụ thuộc ngôn ngữ Windows của máy chạy test
