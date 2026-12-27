import time
import pytest

def test_background_worker_reports_progress_and_finishes(tmp_path, monkeypatch):
    """Lỗi L0: tin tiến độ từ thread làm chết vòng _poll và treo UI."""
    import app.database as db
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "ui.db")
    import app.ui.main_window as mw
    monkeypatch.setattr(mw, "connect", lambda: db.connect(tmp_path / "ui.db"))
    try:
        a = mw.App()
    except Exception as e:                      # máy không có display
        pytest.skip(str(e))
    done = []
    a.run_bg(lambda con, say: (say("tiến độ 1"), say("tiến độ 2"), "ok")[-1], done.append)
    a.run_bg(lambda con, say: 1 / 0, done.append, lambda e: done.append(type(e).__name__))
    t0 = time.time()
    while len(done) < 2 and time.time() - t0 < 5:
        a.update(); time.sleep(0.05)
    a.destroy()
    assert sorted(done) == ["ZeroDivisionError", "ok"]

def test_poll_survives_a_failing_callback(tmp_path, monkeypatch):
    """N3: callback ném lỗi không được làm chết _poll."""
    import app.database as db
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "ui.db")
    import app.ui.main_window as mw
    monkeypatch.setattr(mw, "connect", lambda: db.connect(tmp_path / "ui.db"))
    try:
        a = mw.App()
    except Exception as e:
        pytest.skip(str(e))
    done, fired = [], []
    def bad(r):
        fired.append(1)
        {}["boom"]                                             # on_ok ném KeyError
    a.run_bg(lambda con, say: "x", bad)
    t0 = time.time()
    while not fired and time.time() - t0 < 5:                  # đợi callback lỗi chạy xong TRƯỚC khi gửi job 2 (tránh phụ thuộc thứ tự)
        a.update(); time.sleep(0.05)
    a.run_bg(lambda con, say: "y", done.append)
    t0 = time.time()
    while not done and time.time() - t0 < 5:
        a.update(); time.sleep(0.05)
    a.destroy()
    assert fired and done == ["y"]


def test_sort_and_color_tags():
    import tkinter as tk
    from tkinter import ttk
    from app.ui.tabs_discover import style_tree, add_row
    root = tk.Tk(); root.withdraw()
    try:
        t = ttk.Treeview(root, columns=("a", "Điểm"), show="headings"); style_tree(t)
        for n, sc in (("x", "30"), ("y", "75"), ("z", "Không đủ dữ liệu"), ("w", "55*")):
            add_row(t, (n, sc))
        tags = {t.set(k, "a"): t.item(k, "tags")[0] for k in t.get_children()}
        assert tags == {"x": "low", "y": "good", "z": "low", "w": "mid"}
        root.tk.call(t.heading("Điểm", "command"))
        assert [t.set(k, "a") for k in t.get_children()] == ["x", "w", "y", "z"] or [t.set(k, "a") for k in t.get_children()] == ["y", "w", "x", "z"]
    finally:
        root.destroy()


def test_selecting_row_shows_evidence():
    import tkinter as tk
    from tkinter import ttk
    from app.ui.tabs_discover import COLS, setup_columns, add_row
    root = tk.Tk(); root.withdraw()
    try:
        lbl = ttk.Label(root)
        t = ttk.Treeview(root, columns=COLS, show="headings"); setup_columns(t, lbl)
        iid = add_row(t, ("x", "70") + ("–",) * (len(COLS) - 2), "Trends TB7=5")
        t.selection_set(iid); root.update()
        assert "Trends TB7=5" in lbl.cget("text")
    finally:
        root.destroy()


def test_pick_candidates_prefers_related_and_skips_known_no_data():
    from app.ui.tabs_discover import pick_candidates
    rel = [{"text": "R1"}, {"text": "r2"}]
    out = [{"text": "tag dài lắm"}]
    ac = [{"text": "a1"}, {"text": "a2"}, {"text": "r1"}]
    assert pick_candidates("seed", rel, out, ac, n=4) == ["seed", "r1", "r2", "tag dài lắm"]
    assert pick_candidates("seed", rel, out, ac, {"r2", "tag dài lắm"}, n=4) == ["seed", "r1", "a1", "a2"]
    assert pick_candidates("seed", rel, out, [], {"r2"}, n=4) == ["seed", "r1", "tag dài lắm", "r2"]   # thiếu ứng viên: vẫn thử lại từ cũ
    assert pick_candidates("seed", rel, out, ac, n=3, has_trends={"a2"}) == ["seed", "a2", "r1"]      # đã biết có số Trends: lên trước
    assert pick_candidates("seed", [{"text": f"r{i}"} for i in range(30)], out, ac, n=20)[-1] == "r18"  # lấy hết related trước Autocomplete
    assert pick_candidates("seed", rel, out, ac, {"seed"}, n=2)[0] == "seed"                           # seed luôn có, kể cả khi từng thiếu số


def test_score_shown_rounded_down_so_59_7_is_not_60():
    from app.ui.tabs_discover import row_values
    r = {k: None for k in ("text", "date", "score", "demand", "easy", "confidence", "forecast_dir", "sources_json", "momentum",
                           "freshness", "trend_type", "stage", "trends_avg7", "trends_base90")}
    r.update(text="x", date="2026-12-14", score=59.7, demand=50, easy=50, confidence="Cao")
    assert row_values(r)[1] == "59"   # ngưỡng 'đáng làm' là 60: không được làm tròn lên


def test_charts_and_logo_draw_without_error():
    import tkinter as tk
    from app.ui import charts, theme
    root = tk.Tk(); root.withdraw()
    try:
        cv = charts.canvas(root, 150)
        charts.donut(cv, [("a", 3, "#fff"), ("b", 0, "#000")], "3/3", "")     # 1 phần = 100%: vẽ hình tròn, không lỗi arc 360°
        charts.donut(cv, [], "", "trống")
        charts.line(cv, [("2026-12-01", 10), ("2026-12-02", 90)], "")
        from types import SimpleNamespace
        charts._inspect(SimpleNamespace(widget=cv, x=0))
        assert any(cv.itemcget(i, "text") == "2026-12-01   10"
                   for i in cv.find_withtag("probe") if cv.type(i) == "text")
        charts.line(cv, None, "không có số")
        charts._inspect(SimpleNamespace(widget=cv, x=100))
        assert not cv.find_withtag("probe")
        assert any(cv.type(i) == "text" and cv.itemcget(i, "text") == "không có số" for i in cv.find_all())
        assert theme.logo(16).width() == 16
    finally:
        root.destroy()


def test_discover_pie_counts_score_bands(tmp_path, monkeypatch):
    import app.database as db
    import app.ui.main_window as mw
    monkeypatch.setattr(mw, "connect", lambda: db.connect(tmp_path / "ui.db"))
    try:
        a = mw.App()
    except Exception as e:
        pytest.skip(f"no display: {e}")
    try:
        v = a.views["Khám phá"]
        base = {k: None for k in ("date", "score", "demand", "easy", "confidence", "forecast_dir", "sources_json", "momentum",
                                  "freshness", "trend_type", "stage", "trends_avg7", "trends_base90", "evidence")}
        row = lambda t, s, d=50: {**base, "text": t, "date": "2026-12-14", "score": s, "demand": d, "easy": 50}
        v._partial(([row("a", 72), row("b", 59.7), row("c", 20), row("d", 55, None)], ["a", "b", "c", "d", "e"]))
        assert [n for _l, n, _c in v.panel.parts] == [1, 1, 1, 1, 1]    # ≥60 | 40-59 | <40 | thiếu nguồn | đang phân tích
        assert v.tree.selection() == ("a",) and v.view.cards.selection() == ("a",)   # tự chọn từ điểm cao nhất -> biểu đồ hiện ngay
        assert len(v.view.cards.cards) == 5                          # dạng thẻ (mặc định) có đủ 5 từ, kể cả từ đang phân tích
    finally:
        a.destroy()


def test_cards_click_and_ctrl_click_multi_select():
    import tkinter as tk
    from app.ui.cards import CardList
    root = tk.Tk(); root.withdraw()
    try:
        fired = []
        cl = CardList(root, lambda r: {}, "trống", multi=True)
        cl.bind("<<TreeviewSelect>>", lambda e: fired.append(cl.selection()))
        cl.set_items([("1", None, "a"), ("2", None, "b"), ("3", None, "c")])
        class E: state = 0
        class C: state = 0x4
        cl._click("1", E()); cl._click("3", C()); root.update()
        assert cl.selection() == ("1", "3") and cl.clicked
        cl._click("1", C())                                   # Ctrl+bấm lần nữa: bỏ chọn
        assert cl.selection() == ("3",)
        cl.set_items([("3", None, "c")])                      # vẽ lại: giữ lựa chọn còn tồn tại
        assert cl.selection() == ("3",) and cl.exists("3") and not cl.exists("1")
    finally:
        root.destroy()


def test_visible_cols_keeps_priority_order():
    """Cửa sổ hẹp ẩn cột phụ theo thứ tự ưu tiên, không bao giờ giữ cột sau mà bỏ cột trước."""
    from app.ui.cards import visible_cols, OPTIONAL
    prev = set()
    for w in range(300, 1400, 20):
        cols = visible_cols(w)
        assert cols == set(OPTIONAL[:len(cols)]) and prev <= cols
        prev = cols
    assert visible_cols(1400) == set(OPTIONAL)


def test_sparkline_requires_matching_snapshot_and_market(monkeypatch):
    from types import SimpleNamespace
    from app.ui import tabs_discover
    points = [("2026-12-01", 12), ("2026-12-02", 24)]

    def cached(con, kind, key):
        assert kind == "trends" and key == ["music", "VN", "vi", "today 3-m"]
        return "2026-12-02", points

    monkeypatch.setattr(tabs_discover, "cache_last", cached)
    app = SimpleNamespace(con=None, profile=SimpleNamespace(country="VN", language="vi"))
    row = {"date": "2026-12-01", "text": "music"}
    assert tabs_discover.recent_points(app, row) is None
    row["date"] = "2026-12-02"
    assert tabs_discover.recent_points(app, row) == points
