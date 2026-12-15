"""Tab Khám phá: seed input, expand, table with Score, Trend, Forecast 30d, Confidence, Evidence, Source+Date. Export CSV / Copy tags."""
import csv, json, math
from datetime import date, timedelta
from concurrent.futures import ThreadPoolExecutor
from tkinter import filedialog, ttk
import tkinter.font as tkfont
import tkinter as tk
import customtkinter as ctk
from ..database import cache_get, cache_last, cache_put
from ..i18n import _, DIR, STAGE, TREND, label
from ..models import keyword as kwm
from ..providers import autocomplete, trends, youtube_api
from ..tracking import tracker
from ..tracking.tracker import BREAKOUT
from ..utils.errors import NeyKeyError, explain
from . import charts, theme
from .cards import CardList, header, show_cols, visible_cols

MAX_OUTLIER = 4           # tag video outlier: tín hiệu YouTube nóng nhưng hay là cụm dài, hiếm khi có số Trends
MAX_ANALYZE = 20          # 20 từ = 4-8 call Trends + 20 từ qua YouTube (~2100 quota)
# Nhóm cột: số thật của Google Trends (chỉ % đổi của chính từ đó: thang 0-100 bị Google chấm lại theo nhóm tra cùng lúc,
# nên số thô không so được giữa các từ) | số thật của YouTube (top 10 video khi tìm từ đó) | điểm NeyKey tự tính.
COLS = ("Từ khóa", "Điểm", "Trends 7 ngày vs nền", "Trends 3 tháng", "Trends 1 năm", "YT view TB top 10", "YT kênh nhỏ top 10",
        "YT video mới 7 ngày", "Demand", "Momentum", "Dễ chen", "Độ mới", "Xu hướng", "Giai đoạn", "Dự báo 30 ngày", "Tin cậy", "Nguồn · ngày")

def row_values(r):
    """r: sqlite row or dict with keyword+snapshot columns -> tuple for the table. NULL -> 'Không đủ dữ liệu' / '–'."""
    f = lambda v: "–" if v is None else f"{v:.0f}"
    big = lambda k: "–" if (k not in r.keys() or r[k] is None) else f"{r[k]:,.0f}"
    week = "–" if not (r["trends_avg7"] is not None and r["trends_base90"]) else f"{(r['trends_avg7'] / r['trends_base90'] - 1) * 100:+.0f}%"
    g = lambda k: "–" if (k not in r.keys() or r[k] is None) else f"{r[k]:+.0f}%"
    if r["date"] is None:
        score, conf = _("Chưa phân tích"), "–"
    elif r["score"] is None:
        score, conf = _("Không đủ dữ liệu"), "–"
    else:
        partial = "*" if (r["demand"] is None or r["easy"] is None) else ""   # * = điểm một phần (thiếu nguồn), cận dưới
        score, conf = f"{math.floor(r['score'])}{partial}", _(r["confidence"]) if r["confidence"] else "–"
    fc = "–" if r["forecast_dir"] is None else _("Chưa chắc") if r["confidence"] == "Thấp" else \
         f"{label(DIR, r['forecast_dir'])} ({r['forecast_low']:.0f}–{r['forecast_high']:.0f})"   # backtest: tin cậy Thấp không hơn đoán bừa
    src = json.loads(r["sources_json"]) if r["sources_json"] else {}
    srcs = ", ".join(f"{k}:{v['status']}" + (f" {v['date'][8:10]}/{v['date'][5:7]}" if v.get("date") else "")
                     for k, v in src.items() if k != "autocomplete") or "–"
    return (r["text"], score, week, g("growth_3m"), g("growth_12m"), big("top10_avg_views"), big("small_channels_top10"),
            big("new_videos_7d"), f(r["demand"]), f(r["momentum"]), f(r["easy"]), f(r["freshness"]),
            _("Breakout") if is_breakout(r) else label(TREND, r["trend_type"]), label(STAGE, r["stage"]), fc, conf, f"{srcs} · {r['date'] or '–'}")

def pick_candidates(seed, rel_items, out_items, ac, no_trends=(), n=MAX_ANALYZE, has_trends=()):
    """Chọn n từ để phân tích (tốn quota YouTube) sao cho nhiều từ có số Trends nhất (= có xu hướng lên/xuống + dự báo):
    seed -> từ đã biết có số Trends -> mọi Trends related (~50% có số, đo 'cô đơn' 12/2026) -> tag outlier -> Autocomplete (~14%).
    Từ đã biết Trends không có dữ liệu (lần phân tích trước) xuống cuối, chỉ dùng khi thiếu ứng viên."""
    order = list(dict.fromkeys(kwm.norm(x["text"]) for x in [{"text": seed}] + rel_items + out_items[:MAX_OUTLIER] + ac))
    seed = kwm.norm(seed)
    known = [t for t in order if t in has_trends and t != seed]
    rest = [t for t in order if t not in has_trends and t not in no_trends and t != seed]
    return ([seed] + known + rest + [t for t in order if t in no_trends and t != seed])[:n]

def is_breakout(r):
    return "rising_pct" in r.keys() and (r["rising_pct"] or 0) >= BREAKOUT

def make_table(parent, detail=None, height=None):
    """Bảng + thanh cuộn ngang (17 cột không vừa màn hình nhỏ). -> (khung để pack, tree)."""
    box = ctk.CTkFrame(parent, fg_color="transparent")
    tree = ttk.Treeview(box, columns=COLS, show="headings", **({"height": height} if height else {}))
    xs = ttk.Scrollbar(box, orient="horizontal", command=tree.xview)
    tree.configure(xscrollcommand=xs.set)
    xs.pack(side="bottom", fill="x")
    tree.pack(fill="both", expand=True)
    setup_columns(tree, detail)
    return box, tree

def setup_columns(tree, detail=None):
    """Tiêu đề cột theo ngôn ngữ + màu/sắp xếp; detail = label hiện bằng chứng của dòng đang chọn."""
    for c in COLS:
        tree.heading(c, text=_(c), anchor="w")
        tree.column(c, width=230 if c in ("Từ khóa", "Nguồn · ngày") else 175 if c.startswith(("Trends", "YT", "Dự báo")) else 108,
                    anchor="w", stretch=False)   # không co cột: dư thì cuộn ngang
    style_tree(tree)
    tree.evidence = {}
    if detail is not None:
        def show(_e):
            sel = tree.selection()
            ev = tree.evidence.get(sel[0]) if sel else None
            detail.configure(text=(_("Bằng chứng: {e}", e=ev) if ev else _("Chọn 1 dòng để xem bằng chứng (số liệu đã dùng để chấm điểm).")))
        tree.bind("<<TreeviewSelect>>", show)
        show(None)

def _num(v):
    try:
        return float(str(v).rstrip("*%").replace(",", ""))   # "75*", "+86%", "1,028,825" đều sắp xếp như số
    except ValueError:
        return None

def style_tree(tree):
    """Màu cột Điểm theo ngưỡng + bấm tiêu đề để sắp xếp (số trước, '–'/chữ sau; bấm lần nữa đảo chiều)."""
    tree.tag_configure("good", foreground=theme.GOOD)
    tree.tag_configure("mid", foreground=theme.TEXT)   # chỉ tô xanh dòng đáng làm; vàng cả dòng mỏi mắt
    tree.tag_configure("low", foreground=theme.LOW)
    state = {}
    def sort(col):
        i = tree["columns"].index(col)
        rev = state[col] = not state.get(col, True)
        rows = [(tree.set(k, col), k) for k in tree.get_children("")]
        nums = sorted(((_num(v), k) for v, k in rows if _num(v) is not None), key=lambda x: x[0], reverse=rev)
        rest = sorted(((v, k) for v, k in rows if _num(v) is None), key=lambda x: x[0].lower(), reverse=rev)
        for n, (_, k) in enumerate(nums + rest if nums else rest):
            tree.move(k, "", n)
    for c in tree["columns"]:
        tree.heading(c, command=lambda c=c: sort(c))
    if "Điểm" in tree["columns"]:
        tree.column("Điểm", width=125)   # vừa chữ 'Không đủ dữ liệu'
    fit_headings(tree)

def fit_headings(tree):
    """Cột luôn đủ rộng cho tiêu đề (tiếng Anh thường dài hơn tiếng Việt); phần nới thêm lấy bớt từ cột co giãn rộng nhất (vd Tiêu đề)."""
    hf = tkfont.Font(root=tree, font=(theme.FONT, 10, "bold"))   # đúng font của Treeview.Heading
    extra = 0
    for c in tree["columns"]:
        need, w = hf.measure(tree.heading(c)["text"]) + 18, tree.column(c)["width"]
        if w < need:
            tree.column(c, width=need); extra += need - w
    wide = [c for c in tree["columns"] if tree.column(c)["stretch"]]
    if extra and wide:
        c = max(wide, key=lambda c: tree.column(c)["width"])
        tree.column(c, width=max(220, tree.column(c)["width"] - extra))

def add_row(tree, values, evidence=None, **kw):
    sc = _num(values[1])
    tag = "low" if sc is None else "good" if sc >= 60 and not str(values[1]).endswith("*") else "mid" if sc >= 40 else "low"
    iid = tree.insert("", "end", values=values, tags=(tag,), **kw)
    if hasattr(tree, "evidence"):
        tree.evidence[iid] = evidence
    return iid

def score_parts(rows):
    """Chia các từ theo ngưỡng điểm cho biểu đồ tròn. Điểm một phần (thiếu nguồn) tính là Thiếu dữ liệu."""
    n = {"good": 0, "mid": 0, "low": 0, "none": 0}
    for r in rows:
        if r["date"] is None:
            continue
        n["none" if r["score"] is None or r["demand"] is None or r["easy"] is None else
          "good" if r["score"] >= 60 else "mid" if r["score"] >= 40 else "low"] += 1
    return [(_("Đáng làm (≥60)"), n["good"], theme.GOOD), (_("Cân nhắc (40–59)"), n["mid"], theme.MID),
            (_("Yếu (<40)"), n["low"], theme.BAD), (_("Thiếu dữ liệu"), n["none"], theme.NODATA)]

LEVEL = ((70, "Cao", "GOOD"), (40, "Vừa", "MID"), (0, "Thấp", "BAD"))   # tên màu: lấy theo chế độ sáng/tối lúc vẽ
METRICS = (("demand", "Nhu cầu", "Mức người ta đang tìm từ này trên Google Trends (so với chính nó trong 90 ngày)."),
           ("momentum", "Đà tăng", "Tốc độ tăng gần đây: 7 ngày và 30 ngày so với nền."),
           ("easy", "Dễ chen", "Top 10 YouTube có nhiều kênh nhỏ / video mới không. Cao = kênh nhỏ dễ lên top."),
           ("freshness", "Độ mới", "Video top 10 còn mới hay đã cũ. Cao = chủ đề đang được làm gần đây."))

def verdict(r):
    """Câu kết luận cho người mới: điểm cao nhưng đang xuống thì nói rõ 'làm ngay', không để 2 tín hiệu cãi nhau. -> (chữ, màu)"""
    tt, s = r["trend_type"], r["score"]
    wk = dict(zip(COLS, row_values(r))).get("Trends 7 ngày vs nền", "")
    if s < 40:
        return _("Điểm thấp: ít người tìm hoặc khó chen. Ưu tiên từ khác."), theme.BAD
    if tt == "declining":
        return ((_("⚠ Vẫn cao hơn bình thường nhưng đang giảm từ đỉnh: nếu làm thì làm ngay trong 1–2 tuần."), theme.MID) if wk.startswith("+")
                else (_("Đang giảm: nên chọn từ khác."), theme.BAD))
    if tt == "spike":
        return _("Vừa tăng vọt, có thể chỉ là sóng ngắn: làm nhanh, hoặc theo dõi thêm vài ngày."), theme.MID
    if tt == "climbing":
        return (_("Đang lên đều: thời điểm tốt để làm.") if s >= 60 else _("Đang lên nhưng điểm vừa: làm được, chưa phải ưu tiên số 1.")), theme.GOOD
    if tt == "seasonal":
        return _("Theo mùa: làm trước mùa cao điểm 2–4 tuần."), theme.TEXT
    return _("Đang đi ngang: làm được, không gấp."), theme.TEXT

class ChartPanel(ctk.CTkScrollableFrame):
    """Khung bên phải: tổng quan (tròn) + từ đang chọn: đồng hồ điểm, chỉ số Cao/Vừa/Thấp, đường Trends lên xuống, bằng chứng.
    Cuộn được: màn hình thấp vẫn xem đủ."""
    def __init__(self, parent, app, empty_text):
        super().__init__(parent, fg_color="transparent", width=372)
        self.app, self.empty_text, self.parts, self.tree = app, empty_text, None, None
        card = lambda: theme.card(self)
        head = lambda parent, text: ctk.CTkLabel(parent, text=text, anchor="w", font=(theme.FONT_SEMI, 14), text_color=theme.TEXT)
        c1 = card(); c1.pack(fill="x")
        head(c1, _("Tổng quan kết quả")).pack(fill="x", padx=14, pady=(10, 0))
        self.pie = charts.canvas(c1, 130); self.pie.configure(bg=theme.SURF)
        self.pie.pack(fill="x", padx=6, pady=(4, 10))
        c2 = card(); c2.pack(fill="both", expand=True, pady=(10, 0))
        self.kw_title = head(c2, _("Chọn 1 từ trong bảng để xem biểu đồ."))
        self.kw_title.configure(wraplength=330, justify="left")
        self.verdict = ctk.CTkLabel(c2, text="", anchor="w", justify="left", wraplength=330, font=(theme.FONT_SEMI, 12), text_color=theme.TEXT)
        self.kw_title.pack(fill="x", padx=14, pady=(10, 0))
        self.verdict.pack(fill="x", padx=14, pady=(2, 0))   # 1 câu kết luận: gộp điểm + xu hướng để người mới biết nên làm gì
        g = ctk.CTkFrame(c2, fg_color="transparent"); g.pack(fill="x", padx=8, pady=(4, 0))
        self.gauge = charts.canvas(g, 104); self.gauge.configure(bg=theme.SURF, width=150)
        self.gauge.pack(side="left")
        self.gauge.after_idle(lambda: charts.gauge(self.gauge, None, "–", "", theme.MUTED))
        chips = ctk.CTkFrame(g, fg_color="transparent"); chips.pack(side="left", fill="x", expand=True, padx=(4, 6))
        self.chips = {}
        for k, name, tip in METRICS:
            row = ctk.CTkFrame(chips, fg_color="transparent"); row.pack(fill="x", pady=1)
            ctk.CTkLabel(row, text=_(name), font=(theme.FONT, 12), text_color=theme.MUTED, anchor="w", width=78, height=22).pack(side="left")
            theme.help_icon(row, _(tip)).pack(side="left")
            self.chips[k] = ctk.CTkLabel(row, text="–", height=22, corner_radius=11, fg_color=theme.LINE, text_color=theme.TEXT, font=(theme.FONT_SEMI, 11))
            self.chips[k].pack(side="right", ipadx=6)
        row = ctk.CTkFrame(c2, fg_color="transparent"); row.pack(fill="x", padx=14, pady=(2, 0))
        self.sub = ctk.CTkLabel(row, text=_("Google Trends: mức quan tâm theo thời gian (0–100, tương đối)"), text_color=theme.MUTED,
                                font=(theme.FONT, 11), anchor="w", wraplength=220, justify="left")
        self.sub.pack(side="top", anchor="w")
        self.span = ctk.CTkSegmentedButton(row, values=[_("7 ngày"), _("30 ngày"), _("3 tháng"), _("1 năm")], command=lambda _v: self.chart(),
                                           selected_color=theme.PRIMARY, selected_hover_color=theme.PRIMARY_HOVER, fg_color=theme.SURF, unselected_color=theme.SURF)
        theme.roomy(self.span, 8); self.span.set(_("3 tháng")); self.span.pack(side="top", anchor="e", pady=(4, 0))
        self.line = charts.canvas(c2, 170); self.line.configure(bg=theme.SURF)
        self.line.pack(fill="x", padx=6, pady=(6, 4))
        self.detail = ctk.CTkLabel(c2, text="", anchor="nw", justify="left", wraplength=330, text_color=theme.MUTED, font=(theme.FONT, 12))
        self.detail.pack(fill="both", expand=True, padx=14, pady=(0, 10))
        self.pie.bind("<Configure>", lambda e: self._pie())
        self.line.bind("<Configure>", lambda e: self.chart())

    def attach(self, src, row_of, iid_text):
        """src: bảng hoặc danh sách thẻ. row_of(iid) -> dòng dữ liệu (None = đang phân tích); iid_text(iid) -> từ khóa."""
        self.row_of, self.iid_text = row_of, iid_text
        src.bind("<<TreeviewSelect>>", lambda e, s=src: (setattr(self, "tree", s), self.chart()), add="+")

    def set_parts(self, parts):
        self.parts = parts
        self._pie()

    def _pie(self):
        if not self.parts or not sum(n for _l, n, _c in self.parts):
            return charts.donut(self.pie, [], "", self.empty_text)
        charts.donut(self.pie, self.parts, f"{self.parts[0][1]}/{sum(n for _l, n, _c in self.parts)}", "")

    def _detail_numbers(self, r):
        """Đồng hồ điểm + chip Cao/Vừa/Thấp cho 4 chỉ số (giống vidIQ: điểm tổng + Volume/Competition)."""
        ok = r is not None and r["date"] is not None and r["score"] is not None
        sc = row_values(r)[1] if ok else ""
        partial = sc.endswith("*")
        color = theme.NODATA if not ok or partial else theme.GOOD if r["score"] >= 60 else theme.MID if r["score"] >= 40 else theme.BAD
        band = (_("Thiếu dữ liệu") if partial else _("Đáng làm") if r["score"] >= 60 else _("Cân nhắc") if r["score"] >= 40 else _("Yếu")) if ok else \
               (_("Đang phân tích…") if r is None else _("Chưa phân tích"))
        charts.gauge(self.gauge, r["score"] if ok else None, sc.rstrip("*") if ok else "–", band, color)
        for k, ch in self.chips.items():
            v = r[k] if r is not None and r["date"] is not None else None
            lv = next(((t, getattr(theme, c)) for th, t, c in LEVEL if v is not None and v >= th), None)
            idle = "…" if r is None else "–" if r["date"] is None else _("Không đủ dữ liệu")   # đang/chưa phân tích: không báo "thiếu dữ liệu" oan
            ch.configure(text=f"{_(lv[0])} · {v:.0f}" if lv else idle, fg_color=lv[1] if lv else theme.LINE,
                         text_color=theme.ON_BADGE if lv else theme.MUTED)
        text, col = verdict(r) if ok and not partial else ("", theme.TEXT)
        self.verdict.configure(text=text, text_color=col)

    def chart(self):
        """Đường Trends của từ đang chọn, lấy từ bản đã tra gần nhất (không gọi mạng)."""
        sel, p = (self.tree.selection() if self.tree else ()), self.app.profile
        if not sel or not p:
            return charts.line(self.line, None, _("Chọn 1 từ trong bảng để xem biểu đồ."))
        r, t = self.row_of(sel[0]), self.iid_text(sel[0])
        self.kw_title.configure(text=t)
        self._detail_numbers(r)
        span = self.span.get()
        tf = "today 12-m" if span == _("1 năm") else "today 3-m"
        day, pts = cache_last(self.app.con, "trends", [t, p.country, p.language, tf])
        last = {_("7 ngày"): 7, _("30 ngày"): 30}.get(span)
        if pts and last:   # số 3 tháng là theo ngày: 7/30 ngày = cắt đuôi, không gọi thêm Google
            pts = pts[-last:]
        sub = _("Google Trends: mức quan tâm theo thời gian (0–100, tương đối)")
        self.sub.configure(text=sub + (_(" · tra ngày {d}", d=f"{day[8:10]}/{day[5:7]}") if day and day != date.today().isoformat() else ""))
        empty = (_("Đang phân tích…") if r is None else _("Chưa phân tích từ này. Bấm Phân tích để có biểu đồ.") if r["date"] is None
                 else _("Chưa có số Google Trends cho từ này (quá ít người tìm).") if day else _("Chưa có biểu đồ: bấm Phân tích lại để tải đường Trends."))
        charts.line(self.line, pts, empty)
        ev = r["evidence"] if r is not None and r["date"] is not None else None
        made = ""
        if r is not None and "made_video_id" in r.keys() and r["made_video_id"]:
            v = lambda k: "…" if r[k] is None else f"{r[k]:,.0f}"
            made = _("Video đã làm {id}: view sau 7 ngày {a}, sau 30 ngày {b}", id=r["made_video_id"], a=v("actual_views_7d"), b=v("actual_views_30d"))
        self.detail.configure(text="\n".join(x for x in (_("Bằng chứng: {e}", e=ev) if ev else "", made) if x))

class ResultView(ctk.CTkFrame):
    """Kết quả dạng thẻ (mặc định, dễ đọc) hoặc bảng chi tiết đủ 17 cột. Hai dạng luôn cùng dữ liệu, cùng dòng đang chọn."""
    def __init__(self, parent, panel, row_of, iid_text, empty_text, multi=False):
        super().__init__(parent, fg_color="transparent")
        self.box, self.tree = make_table(self)
        self.cards = CardList(self, lambda r: dict(zip(COLS, row_values(r))), empty_text, multi)
        self.head = header(self)
        self.head.pack(fill="x", pady=(0, 2))
        self.cards.pack(fill="both", expand=True)
        self.mode = "cards"
        for src in (self.tree, self.cards):
            panel.attach(src, row_of, iid_text)
        self.user_pick = False   # người dùng đã tự bấm chọn: giữ lựa chọn đó khi vẽ lại
        self.tree.bind("<ButtonRelease-1>", lambda e: setattr(self, "user_pick", True), add="+")
        self.cards.bind("<<TreeviewSelect>>", lambda e: setattr(self, "user_pick", self.cards.clicked), add="+")
        tk.Misc.bind(self, "<Configure>", self._fit, add="+")   # CTkFrame.bind gắn vào canvas bên trong, e.widget không phải self

    def _fit(self, e):
        """Cửa sổ hẹp: bớt cột phụ trên thẻ + tiêu đề, tên từ khóa luôn đủ chỗ đọc."""
        if e.widget is self:
            cols = visible_cols(theme.unscale(self, e.width))
            if cols != self.cards.cols:
                show_cols(self.head, cols)
                self.cards.set_cols(cols)

    def switch(self, parent):
        seg = ctk.CTkSegmentedButton(parent, values=[_("Thẻ"), _("Bảng chi tiết")], command=self._show, height=36,
                                     selected_color=theme.PRIMARY, selected_hover_color=theme.PRIMARY_HOVER, fg_color=theme.SURF2, unselected_color=theme.SURF2)
        seg.set(_("Thẻ"))
        return theme.roomy(seg)

    def _show(self, v):
        sel = self.selection()
        for w in (self.head, self.cards, self.box):
            w.pack_forget()
        self.mode = "table" if v == _("Bảng chi tiết") else "cards"
        if self.mode == "cards":
            self.head.pack(fill="x", pady=(0, 2))
        (self.cards if self.mode == "cards" else self.box).pack(fill="both", expand=True)
        if sel:
            self._select(sel)

    def active(self):
        return self.cards if self.mode == "cards" else self.tree

    def selection(self):
        return self.active().selection()

    def _select(self, sel):
        self.tree.selection_set(sel)
        if self.cards.exists(sel[0]):
            self.cards.selection_set(sel[0])

    def fill(self, items, first=None):
        """items: [(iid, row hoặc None = đang phân tích, từ khóa)]. first: dòng chọn sẵn khi người dùng chưa tự chọn."""
        sel = self.selection()
        self.tree.delete(*self.tree.get_children())
        self.tree.evidence = {}
        for iid, r, t in items:
            add_row(self.tree, row_values(r) if r is not None else (t, _("Đang phân tích…")) + ("–",) * (len(COLS) - 2),
                    r["evidence"] if r is not None else None, iid=iid)
        self.cards.set_items(items)
        if self.user_pick and sel and self.tree.exists(sel[0]):
            self._select(sel)
        elif first is not None:
            self.user_pick = False
            self._select((first,))

class DiscoverTab(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color="transparent")
        self.app, self.rows = app, []
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", pady=(4, 10))
        theme.btn(bar, _("Xuất CSV"), self.export, kind="ghost", height=40).pack(side="right", padx=(6, 0))
        theme.btn(bar, _("Sao chép tag"), self.copy_tags, kind="ghost", height=40).pack(side="right", padx=(6, 0))
        search = ctk.CTkFrame(bar, fg_color="transparent")   # gói sau cùng: cửa sổ hẹp thì ô tìm co lại, nút phụ không bị đẩy mất
        self.btn = theme.btn(search, _("Khám phá"), self.go, height=42, width=130, font=(theme.FONT_SEMI, 15))
        self.btn.pack(side="right", padx=(8, 0))
        self.seed = ctk.CTkEntry(search, width=160, height=42, font=(theme.FONT, 15), placeholder_text=_("Nhập chủ đề, ví dụ: cô đơn"))
        self.seed.pack(side="left", fill="x", expand=True)
        self.seed.bind("<Return>", lambda e: self.go())
        body = ctk.CTkFrame(self, fg_color="transparent")
        self.panel = ChartPanel(body, app, _("Bấm Khám phá để xem tổng quan."))
        self.panel.pack(side="right", fill="y", padx=(10, 0))
        self.view = ResultView(body, self.panel, lambda iid: next((r for r in self.rows if r["text"] == iid), None), lambda iid: iid,
                               _("Nhập 1 chủ đề (ví dụ: cô đơn) rồi bấm Khám phá.\nNeyKey sẽ tìm bộ từ khóa và chấm điểm từng từ."))
        self.view.pack(side="left", fill="both", expand=True)
        self.view.cards.empty_extra = self._examples
        self.view.switch(bar).pack(side="right", padx=(6, 0))
        search.pack(side="left", fill="x", expand=True, padx=(0, 14))
        self.tree = self.view.tree
        self.note = ctk.CTkLabel(self, text=_("Google Trends / YouTube = số thật lấy từ Google Trends và YouTube (top 10 video khi tìm từ đó). Điểm = NeyKey tự tính, ≥60 là đáng làm. Không có “lượt tìm/tháng” vì Google và YouTube không công bố số này.") + " " + _("Điểm có dấu * = thiếu nguồn dữ liệu, chưa chấm đủ."),
                                 anchor="w", justify="left", wraplength=1000,
                                 text_color=theme.MUTED, font=(theme.FONT, 11))
        self.note.pack(side="bottom", fill="x", pady=(6, 0)); theme.autowrap(self.note)   # pack đáy trước bảng: cửa sổ thấp thì bảng co, không đẩy chữ khuất
        body.pack(fill="both", expand=True)

    def refresh(self):
        pass

    def _examples(self, box):
        """Màn trống: vài chủ đề mẫu, bấm là chạy luôn (người mới không phải nghĩ nên gõ gì)."""
        ctk.CTkLabel(box, text=_("Thử ngay:"), text_color=theme.FAINT, font=(theme.FONT, 12)).pack(pady=(18, 6))
        row = ctk.CTkFrame(box, fg_color="transparent")
        row.pack()
        lang = getattr(self.app.profile, "language", "vi")
        for w in (("cô đơn", "chữa lành", "nấu ăn ngon") if lang == "vi" else ("lofi music", "home workout", "easy recipes")):
            theme.btn(row, w, lambda w=w: self._try(w), kind="ghost", height=32, corner_radius=16).pack(side="left", padx=4)

    def _try(self, w):
        self.seed.delete(0, "end"); self.seed.insert(0, w); self.go()

    def go(self):
        seed, p = self.seed.get().strip(), self.app.profile
        if not p:
            return self.app.say(_("Chưa có profile. Vào tab Cài đặt tạo profile trước."))
        if not seed:
            return
        self.btn.configure(state="disabled")
        self.view.user_pick = False
        self.app.say(_("Đang nở từ khóa từ Autocomplete…"))

        def work(con, say):
            def rel_job():   # Trends related (top+rising) = từ chắc chắn có dữ liệu; Autocomplete đuôi dài thường quá thưa
                try:
                    return trends.get_related_rising(seed, geo=p.country, hl=p.language) or {}
                except Exception as e:
                    say(_("Bỏ qua Trends related: {e}", e=explain(e)))
                    return None   # None = lỗi: không lưu cache
            def out_job():   # video outlier (view >= 3x trung vị kênh): chủ đề đang chạy thật, không cần Trends có số
                try:
                    return list(youtube_api.outlier_ideas(seed, p.country, p.language))
                except Exception as e:
                    say(_("Bỏ qua video outlier: {e}", e=explain(e)))
                    return None
            key = [kwm.norm(seed), p.country, p.language]
            (rel_hit, rel), (out_hit, out) = cache_get(con, "related", key), cache_get(con, "outlier", key)   # seed đã tra hôm nay: không gọi lại
            from ..models.snapshot import latest_by_profile
            month_ago = (date.today() - timedelta(days=30)).isoformat()   # quá 30 ngày thì cho thử lại: từ có thể đã nổi lên
            recent = [(r["text"], json.loads(r["sources_json"]).get("trends", {}).get("status")) for r in latest_by_profile(con, p.id)
                      if r["date"] and r["date"] >= month_ago and r["sources_json"]]
            no_trends = {t for t, st in recent if st == "no_data"}
            has_trends = {t for t, st in recent if st == "ok"}
            rel_list = lambda rel: [{"text": q, "source": "trends_related", "pos": 0} for k in ("rising", "top") for q, _v in rel.get(k, [])]
            with ThreadPoolExecutor(3) as ex:   # 3 nguồn độc lập (Autocomplete / Trends / YouTube): chạy cùng lúc
                f_rel = None if rel_hit else ex.submit(rel_job)
                f_out = None if out_hit else ex.submit(out_job)
                f_ac = ex.submit(autocomplete.expand_seed, seed, p.language, p.country, progress=lambda i, n: say(_("Autocomplete {i}/{n}", i=i, n=n)))
                if f_rel and (rel := f_rel.result()) is not None:
                    cache_put(con, "related", key, rel)
                # Trends là chỗ nghẽn (mỗi lần tra cách nhau TRENDS_GAP): tra trước related + seed (chắc chắn được chọn) trong lúc
                # Autocomplete còn chạy ~15s. Kết quả vào cache trong ngày, bước phân tích dùng lại, không gọi Google lần 2.
                pre = [t for t in pick_candidates(seed, rel_list(rel or {}), [], []) if t not in no_trends]
                try:
                    tracker.trends_cached(con, pre, p)
                except NeyKeyError:
                    pass   # 429/mất mạng: bước phân tích sẽ báo rõ
                items = f_ac.result()
                if f_out and (out := f_out.result()) is not None:
                    cache_put(con, "outlier", key, out)
            rel, (out_items, n_hot) = rel or {}, out or ([], 0)
            items_ac = items
            ac_failed, ac_total = getattr(items, "failed", 0), getattr(items, "total", 0)
            rel_items = rel_list(rel)
            items = rel_items + out_items + items
            new = kwm.upsert_many(con, p.id, items, seed=seed)
            kwm.upsert_many(con, p.id, [{"text": seed, "source": "manual"}], seed=seed)   # seed luôn được phân tích: phải có trong DB kể cả khi Autocomplete hỏng
            ac = sorted((x for x in items if x["source"] not in ("trends_related", "yt_outlier")), key=lambda x: (-x.get("hits", 1), x["pos"]))   # nhiều nguồn cùng gợi ý lên trước
            # cùng seed trong ngày: giữ đúng danh sách lần trước (đã có cache YouTube) -> Khám phá lại không tốn quota; sang ngày mới mới đổi từ
            hit, texts = cache_get(con, "picks", key)
            if not (hit and texts):
                texts = pick_candidates(seed, rel_items, out_items, ac, no_trends, has_trends=has_trends)
                cache_put(con, "picks", key, texts)
            say(_("{n} gợi ý ({new} mới, {hot} video outlier). Phân tích {k} từ…", n=len(items), new=new, hot=n_hot, k=len(texts)))
            rising = {q: v for q, v in rel.get("rising", [])}
            today = date.today().isoformat()
            def show():   # hiện dần: từ đã chấm hôm nay có số, từ còn lại "Đang phân tích…"
                done = [dict(r) for r in latest_by_profile(con, p.id) if r["text"] in set(texts) and r["date"] == today]
                self.app.post(self._partial, (done, texts))
            show()
            res = tracker.analyze_keywords(con, p, texts, rising=rising, on_saved=show,
                                           progress=lambda i, n, t: say(_("Phân tích {i}/{n}: {t}", i=i, n=n, t=t)))
            rows = [dict(r) for r in latest_by_profile(con, p.id) if r["text"] in set(texts)]
            warns = tracker.source_warnings(res)
            if ac_failed:
                warns.insert(0, _("Autocomplete lỗi {f}/{n} truy vấn, danh sách gợi ý có thể thiếu", f=ac_failed, n=ac_total))
            names = {"yt_autocomplete": "YouTube", "google_autocomplete": "Google", "bing_autocomplete": "Bing", "coccoc_autocomplete": "Cốc Cốc"}
            for src, n in getattr(items_ac, "src_failed", {}).items():
                if n * 2 >= ac_total:   # nguồn hỏng phần lớn truy vấn: báo, các nguồn khác vẫn chạy
                    warns.append(_("Gợi ý {s} lỗi {f}/{n} truy vấn", s=names.get(src, src), f=n, n=ac_total))
            return rows, len(items), warns
        self.app.run_bg(work, self._done, self._fail)

    def _fill(self, rows, pending=()):
        self.view.fill([(r["text"], r, r["text"]) for r in rows] + [(t, None, t) for t in pending], rows[0]["text"] if rows else None)
        self.panel.set_parts(score_parts(rows) + ([(_("Đang phân tích"), len(pending), theme.PEND)] if pending else []))

    def _partial(self, data):
        done, texts = data
        have = {r["text"] for r in done}
        self.rows = done
        self._fill(done, [t for t in texts if t not in have])

    def _done(self, res):
        self.rows, total, warns = res
        self._fill(self.rows)
        self.btn.configure(state="normal")
        self.app.say(_("Xong: {k} từ đã phân tích / {n} gợi ý. Phần còn lại xem tab Bộ từ khóa.", k=len(self.rows), n=total)
                     + ("  ⚠ " + " | ".join(warns) if warns else ""))
        self.app.refresh_views()

    def _fail(self, exc):
        self.btn.configure(state="normal")
        self.app.say(_("Lỗi: {e}", e=explain(exc)))

    def export(self):
        if not self.rows:
            return self.app.say(_("Chưa có dữ liệu để export."))
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")])
        if path:
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                w = csv.writer(f)
                w.writerow([_(c) for c in COLS] + [_("Bằng chứng")])
                w.writerows(list(row_values(r)) + [r["evidence"] or ""] for r in self.rows)
            self.app.say(_("Đã export {p}", p=path))

    def copy_tags(self):
        tags, n = [], 0
        for r in self.rows:
            c = len(r["text"]) + (2 if " " in r["text"] else 0) + 1   # YouTube: tag có dấu cách tính thêm 2 dấu ngoặc kép, +1 dấu phẩy
            if r["score"] is not None and n + c <= 500:
                tags.append(r["text"]); n += c
        self.clipboard_clear(); self.clipboard_append(",".join(tags))
        self.app.say(_("Đã copy {n} tag ({c} ký tự / 500).", n=len(tags), c=n))
