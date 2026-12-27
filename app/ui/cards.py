"""Danh sách thẻ từ khóa (thay bảng kiểu Excel cho người dùng phổ thông). API giống Treeview ở phần dùng tới:
selection() / selection_set() / exists() / sự kiện <<TreeviewSelect>>, nên ChartPanel và nút hành động dùng chung được."""
import tkinter.font as tkfont
import customtkinter as ctk
from ..i18n import _
from . import charts, theme

PAGE = 40   # mỗi lần vẽ tối đa 40 thẻ: CustomTkinter chậm khi có hàng trăm widget

def _band(r, score):
    """-> (màu ô điểm, chữ mô tả)"""
    if r is None:
        return theme.PEND, _("Đang phân tích…")
    if r["date"] is None:
        return theme.PEND, _("Chưa phân tích")
    if r["score"] is None or str(score).endswith("*"):
        return theme.NODATA, _("Thiếu dữ liệu")
    s = r["score"]
    return (theme.GOOD, _("Đáng làm")) if s >= 60 else (theme.MID, _("Cân nhắc")) if s >= 40 else (theme.BAD, _("Yếu"))

class CardList(ctk.CTkScrollableFrame):
    def __init__(self, parent, values_of, empty_text, multi=False, points_for=None):
        """values_of(row) -> dict tên cột -> chữ đã định dạng (row_values). multi: Ctrl+bấm để chọn nhiều thẻ."""
        super().__init__(parent, fg_color=theme.SURF, corner_radius=12)
        self.values_of, self.empty_text, self.multi = values_of, empty_text, multi
        self.points_for = points_for
        self.items, self.cards, self._sel, self.shown = [], {}, [], 0
        self.clicked = False   # lần chọn gần nhất do người dùng bấm (không phải chương trình tự chọn)
        self.empty_extra, self.empty_icon = None, "discover"
        self.cols = set(OPTIONAL)   # cột phụ đang hiện (ResultView đổi theo bề rộng)   # hàm(khung) vẽ thêm dưới chữ trống, vd các chủ đề mẫu bấm được
        self.after_idle(lambda: self.items or self.set_items([]))

    # --- giống Treeview ---
    def selection(self):
        return tuple(self._sel)

    def exists(self, iid):
        return any(i == iid for i, _r, _t in self.items)

    def selection_set(self, iid):
        self._sel, self.clicked = [iid], False
        self._paint()
        self.event_generate("<<TreeviewSelect>>")

    # --- dữ liệu ---
    def set_items(self, items):
        """items: [(iid, row hoặc None = đang phân tích, từ khóa)]. Giữ lựa chọn nếu thẻ vẫn còn."""
        self.items = items
        self._sel = [i for i in self._sel if self.exists(i)]
        for w in self.winfo_children():
            w.destroy()
        self.cards, self.shown = {}, 0
        if not items:
            box = ctk.CTkFrame(self, fg_color="transparent")
            box.pack(pady=(42, 20))
            ctk.CTkLabel(box, text=theme.ICONS[self.empty_icon], font=(theme.ICON_FONT, 40), text_color=theme.FAINT).pack()
            ctk.CTkLabel(box, text=self.empty_text, text_color=theme.MUTED, font=(theme.FONT, 15), justify="center", wraplength=360).pack(pady=(14, 0))
            if self.empty_extra:
                self.empty_extra(box)
            return
        self._more()

    def _more(self):
        for w in self.winfo_children():
            if getattr(w, "is_more", False):
                w.destroy()
        for iid, r, t in self.items[self.shown:self.shown + PAGE]:
            self.cards[iid] = self._card(iid, r, t)
        self.shown = min(len(self.items), self.shown + PAGE)
        if self.shown < len(self.items):
            b = ctk.CTkButton(self, text=_("Xem thêm ({n} từ)", n=len(self.items) - self.shown), command=self._more,
                              fg_color=theme.SURF2, hover_color=theme.LINE, text_color=theme.TEXT, height=34, corner_radius=17)
            b.is_more = True
            b.pack(pady=10)
        self._paint()

    def _click(self, iid, e=None):
        if self.multi and e is not None and e.state & 0x4:   # Ctrl+bấm: thêm/bớt thẻ
            self._sel = [i for i in self._sel if i != iid] if iid in self._sel else self._sel + [iid]
        else:
            self._sel = [iid]
        self.clicked = True
        self._paint()
        self.event_generate("<<TreeviewSelect>>")

    def set_cols(self, cols):
        if cols != self.cols:
            self.cols = cols
            for c in self.cards.values():
                show_cols(c, cols)

    def _paint(self):
        for iid, c in self.cards.items():
            selected = iid in self._sel
            if getattr(c, "selected", False) != selected:
                c.selected = selected
                bg = theme.SEL if selected else theme.SURF
                c.configure(border_color=bg, fg_color=bg)
                if selected:
                    c.marker.place(x=2, rely=.5, anchor="w")
                else:
                    c.marker.place_forget()
                if c.spark is not None:
                    c.spark.configure(bg=bg)

    def _card(self, iid, r, text):
        """Một dòng kết quả: Điểm | Từ khóa | 30 ngày | Xu hướng | Trends tuần | YouTube view TB | Dự báo. Chi tiết xem ở khung bên phải."""
        v = self.values_of(r) if r is not None else {}
        score = v.get("Điểm", "")
        color, band = _band(r, score)
        c = ctk.CTkFrame(self, fg_color=theme.SURF, corner_radius=8, border_width=1, border_color=theme.SURF, height=46)
        c.pack(fill="x", padx=5, pady=1)
        c.spark = None
        c.marker = ctk.CTkLabel(c, text="▶", width=10, height=16, font=(theme.FONT, 10),
                                fg_color=theme.SEL, text_color=theme.ACCENT)
        _grid(c)
        num = score if r is not None and r["score"] is not None else ("…" if r is None else "–")
        dark = color in (theme.GOOD, theme.MID, theme.BAD)
        tint = {theme.GOOD: theme.GOOD_BG, theme.MID: theme.MID_BG, theme.BAD: theme.BAD_BG}
        cells = [ctk.CTkLabel(c, text=num, width=44, height=29, corner_radius=4, fg_color=tint.get(color, "transparent"),
                              font=(theme.MONO, 15, "bold"), text_color=color if dark else theme.MUTED)]
        name = ctk.CTkFrame(c, fg_color="transparent", width=NAME_MIN, height=30)
        name.pack_propagate(False)   # chữ dài/rút gọn không đẩy cỡ thẻ: tránh cả danh sách layout lại hàng chục vòng
        cells.append(name)
        nl = ctk.CTkLabel(name, text=text, font=(theme.FONT_SEMI, 14), text_color=theme.TEXT, anchor="w")
        nl.pack(side="left")
        bl = None
        if r is None or r["date"] is None or r["score"] is None:   # chưa có điểm đủ nguồn: nói rõ lý do ngay cạnh tên
            bl = ctk.CTkLabel(name, text=band, font=(theme.FONT, 11), text_color=theme.MUTED)
            bl.pack(side="left", padx=8)
        name.bind("<Configure>", lambda e, nl=nl, bl=bl, text=text: _elide(nl, text, e.width - (bl.winfo_reqwidth() + 16 if bl else 0)))
        if r is not None and r["date"] is not None:
            points = self.points_for(r) if self.points_for else None
            scale = ctk.ScalingTracker.get_widget_scaling(c)
            c.spark = charts.sparkline(c, points, theme.SURF, round(90*scale), round(26*scale))
            cells.append(c.spark)
            trend, tt = v["Xu hướng"], r["trend_type"]
            up = tt in ("climbing", "spike") or trend == _("Breakout")
            down = tt == "declining"
            cells.append(ctk.CTkLabel(c, text=("–" if trend == "–" else ("↗ " if up else "↘ " if down else "→ ") + trend), height=24, corner_radius=5,
                                      fg_color="transparent",
                                      text_color=theme.GOOD if up else theme.BAD if down else theme.MUTED,
                                      font=(theme.FONT_SEMI, 12)))
            wk = v["Trends 7 ngày vs nền"]
            cells.append(ctk.CTkLabel(c, text=wk, width=82, font=(theme.MONO, 14, "bold"),
                                      text_color=theme.MUTED if wk == "–" else theme.GOOD if wk.startswith("+") else theme.BAD))
            cells.append(ctk.CTkLabel(c, text=short(r["top10_avg_views"] if "top10_avg_views" in r.keys() else None), font=(theme.FONT, 13), text_color=theme.TEXT))
            fd = None if r["confidence"] == "Thấp" else r["forecast_dir"]
            cells.append(ctk.CTkLabel(c, text=v["Dự báo 30 ngày"] if fd is None else {"up": "↗ ", "down": "↘ "}.get(fd, "→ ") + v["Dự báo 30 ngày"].split(" (")[0],
                                      font=(theme.FONT, 12), text_color={"up": theme.GOOD, "down": theme.BAD}.get(fd, theme.MUTED)))
        for i, w in enumerate(cells):
            w.grid(row=0, column=i, sticky="ew" if i == 1 else "w", padx=(12 if i == 0 else 6, 6), pady=7)
            w._grid_col = i
        show_cols(c, self.cols)
        for w in [c, c.marker] + cells + list(name.winfo_children()):
            w.bind("<Button-1>", lambda e=None, i=iid: self._click(i, e))
        return c

COLW = (62, 0, 104, 128, 122, 140, 140)   # độ rộng cột (0 = cột tên giãn hết phần còn lại); header và dòng dùng chung nên thẳng hàng
OPTIONAL = (2, 3, 4, 6, 5)   # cửa sổ hẹp: giữ cột theo thứ tự này (30 ngày > Xu hướng > Tuần này > Dự báo > View YouTube), thiếu chỗ thì ẩn bớt
NAME_MIN = 160

def visible_cols(width):
    """Các cột phụ còn hiện được khi danh sách rộng `width` (đơn vị thiết kế), chừa tối thiểu NAME_MIN cho tên từ khóa."""
    room, out = width - COLW[0] - NAME_MIN - 60, set()
    for c in OPTIONAL:
        if COLW[c] > room:
            break   # giữ đúng thứ tự ưu tiên: cột quan trọng hơn không vừa thì cột sau cũng ẩn
        out.add(c); room -= COLW[c]
    return out

def show_cols(frame, cols):
    """Ẩn/hiện ô theo cột trên 1 dòng (thẻ hoặc hàng tiêu đề). grid_remove nhớ vị trí, grid() đặt lại đúng chỗ."""
    scale = ctk.ScalingTracker.get_widget_scaling(frame)
    for c in OPTIONAL:
        frame.grid_columnconfigure(c, minsize=round(COLW[c] * scale) if c in cols else 0)
    for w in frame.winfo_children():
        c = getattr(w, "_grid_col", None)
        if c in OPTIONAL:
            w.grid() if c in cols else w.grid_remove()

def _elide(lbl, text, room):
    """Từ khóa dài hơn chỗ trống: cắt bớt + "…" (tên đầy đủ hiện ở khung bên phải khi chọn), để chữ bên cạnh không bị che."""
    f = tkfont.Font(root=lbl, family=theme.FONT_SEMI, size=-round(14 * ctk.ScalingTracker.get_widget_scaling(lbl)))
    if f.measure(text) <= room:
        t = text
    else:
        t = text
        while t and f.measure(t + "…") > room:
            t = t[:-1]
        t = t.rstrip() + "…"
    if lbl.cget("text") != t:
        lbl.configure(text=t)

def _grid(f):
    scale = ctk.ScalingTracker.get_widget_scaling(f)
    for i, w in enumerate(COLW):
        f.grid_columnconfigure(i, minsize=round(w * scale), weight=0 if w else 1)

def header(parent):
    """Hàng tiêu đề cố định phía trên danh sách thẻ, có ⓘ giải thích (như Google Trends)."""
    h = ctk.CTkFrame(parent, fg_color="transparent")
    _grid(h)
    cols = ((_("Điểm"), _("Điểm NeyKey 0–100 = Nhu cầu 40% + Đà tăng 30% + Dễ chen 20% + Độ mới 10%. ≥60 là đáng làm. Xám = thiếu nguồn dữ liệu nên chưa chấm đủ.")),
            (_("Từ khóa"), None),
            (_("30 ngày"), _("Google Trends trong 30 ngày gần nhất của lần phân tích này. Dấu gạch ngang nghĩa là chưa có biểu đồ khớp ngày.")),
            (_("Xu hướng"), _("Hình dáng đường Google Trends 90 ngày: đang leo, đỉnh, đang xuống, theo mùa. Breakout = Google báo tăng hơn 5000%.")),
            (_("Trends tuần này"), _("Mức tìm kiếm 7 ngày qua so với trung bình 90 ngày trên Google Trends. +45% = tuần này nhiều hơn bình thường 45%.")),
            (_("YouTube view TB"), _("Lượt xem trung bình của 10 video đứng đầu khi tìm từ này trên YouTube (số thật từ YouTube).")),
            (_("Dự báo 30 ngày"), _("Hướng đi của từ trong 30 ngày tới, dự từ đường Trends (kiểm chứng ở Cài đặt → Độ chính xác dự báo). 'Chưa chắc' = đường Trends quá nhiễu, dự báo không hơn đoán bừa nên app không đoán.")))
    for i, (t, tip) in enumerate(cols):
        f = ctk.CTkFrame(h, fg_color="transparent")
        f.grid(row=0, column=i, sticky="w", padx=(18 if i == 0 else 14, 6))   # = lề của dòng (6) + viền (2) + lề ô
        f._grid_col = i
        ctk.CTkLabel(f, text=t, font=(theme.FONT_SEMI, 12), text_color=theme.MUTED).pack(side="left")
        if tip:
            theme.help_icon(f, tip).pack(side="left", padx=(4, 0))
    ctk.CTkFrame(h, fg_color="transparent", width=30, height=1).grid(row=0, column=len(COLW))   # chừa chỗ thanh cuộn của danh sách
    return h

def short(n):
    """1109270 -> 1.1M, 40000 -> 40K: đọc nhanh hơn số đầy đủ (số đầy đủ ở Bảng chi tiết)."""
    if n is None:
        return "–"
    return f"{n / 1e6:.1f}M" if n >= 1e6 else f"{n / 1e3:.0f}K" if n >= 1e3 else f"{n:.0f}"
