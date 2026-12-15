import ast, pathlib
import app.i18n as i18n

def _literals():
    """Mọi chuỗi hằng truyền vào _() trong app/ (kể cả qua bảng nhãn TREND/STAGE/...)."""
    out = set()
    for f in pathlib.Path("app").rglob("*.py"):
        for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if isinstance(n, ast.Call) and getattr(n.func, "id", None) == "_" and n.args and isinstance(n.args[0], ast.Constant):
                out.add(n.args[0].value)
    for table in (i18n.TREND, i18n.STAGE, i18n.DIR, i18n.ALERT):
        out |= set(table.values())
    from app.ui.tabs_discover import COLS
    from app.ui.tabs_settings import STEPS
    out |= set(COLS) | {s for st in STEPS for s in (st[0], st[2])} | {"Cao", "Trung bình", "Thấp", "Khám phá", "Bộ từ khóa", "Theo dõi", "Cài đặt", "Kênh"}
    from app.ui.tabs_channel import VIEWS, TRAFFIC, TYPE   # tên cột/ô số của tab Kênh truyền qua biến
    from app.ui.tabs_settings import OAUTH_STEPS, OAUTH_MODES
    out |= set(OAUTH_MODES.values())
    out |= {s for st in OAUTH_STEPS for s in (st[0], st[2])} | set(TRAFFIC.values())
    out |= {"Xem TB", "% xem", "+Sub", "Giờ xem", "% xem TB", "Sub +/−", "Từ tìm kiếm YouTube", "Nguồn", "Tỉ lệ", "Hợp kênh", "Loại"} | set(TYPE.values())
    out |= set(VIEWS) | {"Tiêu đề", "Đăng", "Dài", "Lượt xem", "So thường lệ", "+7 ngày", "Like", "Bình luận", "Chủ đề", "Cũng gồm", "Số video",
                         "Đánh giá", "Dự báo", "Khớp chủ đề", "Ngoại lệ", "Sub kênh", "Sub", "Video ngoại lệ", "Ngoại lệ cao nhất",
                         "Người đăng ký", "View thường lệ / video"}
    return out

def test_every_ui_string_has_english():
    missing = sorted(s for s in _literals() if s not in i18n.EN)
    assert not missing, missing

def test_english_keeps_placeholders(monkeypatch):
    import string
    for vi, en in i18n.EN.items():
        f = lambda s: sorted(x[1] for x in string.Formatter().parse(s) if x[1])
        assert f(vi) == f(en), vi
    monkeypatch.setattr(i18n, "LANG", "en")
    assert i18n._("Phân tích {i}/{n}: {t}", i=1, n=2, t="x") == "Analysing 1/2: x"
    assert i18n.label(i18n.STAGE, "rising") == "Rising" and i18n.label(i18n.STAGE, None) == "–"
    assert i18n._("câu chưa dịch") == "câu chưa dịch"   # thiếu bản dịch thì hiện tiếng Việt, không lỗi
