"""Tab Kênh (kiểu Optimize + 'Dành cho bạn' của vidIQ): gắn kênh YouTube của profile, xem số kênh + từng video so với
thường lệ, tiến trình sub/view theo ngày, chủ đề + định dạng hợp kênh, từ khóa thư viện khớp kênh, video ngoại lệ + kênh bứt phá cùng chủ đề."""
import webbrowser
from tkinter import ttk
import customtkinter as ctk
from ..database import cache_last
from ..i18n import _, DIR, label
from ..providers import youtube_analytics
from ..tracking import channel
from . import charts, theme
from .cards import short
from .tabs_discover import style_tree
from ..utils.errors import NeyKeyError, explain

VIEWS = ("Video", "Phân tích", "Chủ đề & định dạng", "Dành cho kênh", "Tiến trình")
TRAFFIC = {"YT_SEARCH": "Tìm kiếm YouTube", "RELATED_VIDEO": "Video đề xuất", "SUBSCRIBER": "Trang chủ / kênh đăng ký", "SHORTS": "Nguồn cấp Shorts",
           "YT_CHANNEL": "Trang kênh", "EXT_URL": "Trang web ngoài", "NO_LINK_OTHER": "Trực tiếp / không rõ", "PLAYLIST": "Danh sách phát",
           "YT_PLAYLIST_PAGE": "Trang danh sách phát", "NOTIFICATION": "Thông báo", "END_SCREEN": "Màn hình kết thúc", "YT_OTHER_PAGE": "Trang YouTube khác",
           "HASHTAGS": "Hashtag", "ADVERTISING": "Quảng cáo", "NO_LINK_EMBEDDED": "Video nhúng", "SOUND_PAGE": "Trang âm thanh"}

TYPE = {"shorts": "Shorts", "videoOnDemand": "Video dài", "liveStream": "Phát trực tiếp", "story": "Story"}

def mmss(s):
    return "–" if s is None else f"{int(s) // 60}:{int(s) % 60:02d}"

def x(r):
    return "–" if r is None else ">100×" if r > 100 else f"{r:.1f}×"

def _table(parent, cols, widths, height=None):
    box = theme.card(parent)
    tree = ttk.Treeview(box, columns=cols, show="headings", **({"height": height} if height else {}))
    ys = ttk.Scrollbar(box, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=ys.set)
    ys.pack(side="right", fill="y", padx=(0, 6), pady=8)
    tree.pack(fill="both", expand=True, padx=(8, 0), pady=8)
    for c, w in zip(cols, widths):
        tree.heading(c, text=_(c), anchor="w")
        tree.column(c, width=w, anchor="w", stretch=w >= 300)
    style_tree(tree)
    return box, tree

def _fill(tree, rows):
    tree.delete(*tree.get_children())
    for iid, vals, tag in rows:
        tree.insert("", "end", iid=iid, values=vals, tags=(tag,) if tag else ())

def _tag(r):
    return None if r is None else "good" if round(r, 1) >= 1.5 else "low" if round(r, 1) < 0.8 else None   # so theo số đang hiện (1 chữ số)

def verdict(r):
    return "–" if r is None else _("Hợp kênh") if round(r, 1) >= 1.5 else _("Yếu") if round(r, 1) < 0.8 else _("Bình thường")

class ChannelTab(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color="transparent")
        self.app, self.tps, self.title, self.hist, self.an, self.charts, self.vids = app, [], "", [], None, {}, []
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", pady=(4, 8))
        self.login_btn = theme.btn(bar, _("Đăng nhập kênh"), self.login, kind="ghost", height=40)
        self.login_btn.pack(side="right", padx=(6, 0))
        self.fy_btn = theme.btn(bar, _("Tìm cho kênh (~400 quota)"), self.find_for_you, kind="ghost", height=40)
        self.fy_btn.pack(side="right", padx=(6, 0))
        search = ctk.CTkFrame(bar, fg_color="transparent")   # gói sau cùng: cửa sổ hẹp thì ô link co lại
        search.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.btn = theme.btn(search, _("Đồng bộ kênh"), self.sync, height=40, width=140)
        self.btn.pack(side="right", padx=(8, 0))
        self.link = ctk.CTkEntry(search, width=160, height=40, font=(theme.FONT, 14), placeholder_text=_("Link kênh, vd youtube.com/@chuamuonfilms"))
        self.link.pack(side="left", fill="x", expand=True)
        self.link.bind("<Return>", lambda e: self.sync())
        self.summary = tiles = ctk.CTkFrame(self, fg_color="transparent")
        tiles.pack(fill="x")
        self.tiles = {}
        for i, k in enumerate(("Người đăng ký", "Lượt xem", "Video", "View thường lệ / video")):
            tiles.grid_columnconfigure(i, weight=1, uniform="tile")   # 4 ô rộng bằng nhau
            f = theme.card(tiles)
            f.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 6, 0))
            ctk.CTkLabel(f, text=_(k), text_color=theme.MUTED, font=(theme.FONT, 12), height=20).pack(anchor="w", padx=16, pady=(10, 0))
            v = ctk.CTkLabel(f, text="–", text_color=theme.TEXT, font=(theme.FONT_SEMI, 22), height=30)
            v.pack(anchor="w", padx=16)
            d = ctk.CTkLabel(f, text="", text_color=theme.MUTED, font=(theme.FONT, 11), height=18, anchor="w", justify="left")
            d.pack(fill="x", padx=16, pady=(0, 10))
            theme.autowrap(d, pad=4)
            self.tiles[k] = (v, d)
        self.seg = theme.TabBar(self, [_(v) for v in VIEWS], self._show_page)
        self.seg.pack(fill="x", pady=(14, 0))
        self.src_note = ctk.CTkLabel(self, text="", text_color=theme.MUTED, font=(theme.FONT, 11), anchor="w")
        self.src_note.pack(fill="x", padx=2, pady=(6, 6))
        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True)
        self.pages = {}

        p = self.pages["Video"] = ctk.CTkFrame(body, fg_color="transparent")
        self.video_area = ctk.CTkFrame(p, fg_color="transparent")
        box, self.vtree = _table(self.video_area, ("Tiêu đề", "Loại", "Đăng", "Thời lượng", "Lượt xem", "So thường lệ", "+7 ngày", "Xem TB", "% xem", "+Sub", "Like", "Bình luận"),
                                 (420, 70, 95, 60, 90, 130, 80, 80, 70, 60, 55, 90))
        box.pack(fill="both", expand=True)
        self.vtree.bind("<Double-1>", lambda e: self._open(self.vtree, "https://youtu.be/{}"))
        theme.autowrap(ctk.CTkLabel(self.video_area, text=_("So thường lệ = view ÷ trung vị view các video cùng loại của kênh (Shorts so với Shorts, video dài so với video dài; video ≥ 3 ngày). Xanh ≥ 1,5×, xám < 0,8×. Loại có '?' là đoán theo độ dài (đăng nhập kênh để YouTube phân loại). Bấm đúp để mở video."),
                     text_color=theme.MUTED, font=(theme.FONT, 11), anchor="w", justify="left")).pack(fill="x", pady=(4, 0))

        self.connect_panel = theme.card(p)
        instructions = ctk.CTkFrame(self.connect_panel, fg_color="transparent")
        instructions.pack(anchor="w", padx=30, pady=30)
        theme.h2(instructions, _("Kết nối kênh YouTube")).pack(anchor="w")
        ctk.CTkLabel(instructions, text=_("Dán đường dẫn kênh vào ô phía trên rồi chọn Đồng bộ kênh.\nDùng API key để xem số liệu công khai. Đăng nhập để xem thêm thời gian xem và nguồn truy cập."),
                     text_color=theme.MUTED, justify="left", anchor="w", wraplength=680).pack(anchor="w", pady=(10, 18))
        theme.btn(instructions, _("Cài đặt API key"), self._open_key, kind="ghost").pack(anchor="w")

        p = self.pages["Phân tích"] = ctk.CTkFrame(body, fg_color="transparent")
        self.an_note = ctk.CTkLabel(p, text="", anchor="w", justify="left", wraplength=1200, text_color=theme.MUTED, font=(theme.FONT, 12))
        self.an_note.pack(fill="x", padx=4)
        theme.autowrap(self.an_note)
        self.an_warn_box = ctk.CTkFrame(p, fg_color=theme.MID_BG, corner_radius=12)   # cảnh báo người xem bỏ sớm: nền vàng nhạt, nổi hơn ghi chú
        self.an_warn = ctk.CTkLabel(self.an_warn_box, text="", anchor="w", justify="left", wraplength=1150, text_color=theme.MID, font=(theme.FONT, 12))
        self.an_warn.pack(fill="x", padx=14, pady=8)
        theme.autowrap(self.an_warn)
        row = ctk.CTkFrame(p, fg_color="transparent")
        row.pack(fill="x", pady=(4, 6))
        self.an_tiles = {}
        for i, k in enumerate(("Lượt xem", "Giờ xem", "Xem TB", "% xem TB", "Sub +/−", "Từ tìm kiếm YouTube")):
            row.grid_columnconfigure(i, weight=1, uniform="an")
            f = theme.card(row)
            f.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 6, 0))
            ctk.CTkLabel(f, text=_(k), text_color=theme.MUTED, font=(theme.FONT, 12)).pack(anchor="w", padx=12, pady=(6, 0))
            v = ctk.CTkLabel(f, text="–", text_color=theme.TEXT, font=(theme.FONT_SEMI, 20))
            v.pack(anchor="w", padx=12, pady=(0, 6))
            self.an_tiles[k] = v
        low = ctk.CTkFrame(p, fg_color="transparent")
        low.pack(fill="both", expand=True)
        lf = ctk.CTkFrame(low, fg_color="transparent")
        lf.pack(side="left", fill="both", expand=True)
        ctk.CTkLabel(lf, text=_("Lượt xem theo ngày"), font=(theme.FONT_SEMI, 14), text_color=theme.TEXT, anchor="w").pack(fill="x", padx=4)
        self.an_chart = charts.canvas(lf, 230)
        self.an_chart.pack(fill="x", padx=4)
        self.an_chart.bind("<Configure>", lambda e: self._draw_charts())
        rf = ctk.CTkFrame(low, fg_color="transparent")
        rf.pack(side="right", fill="both", padx=(10, 0))
        ctk.CTkLabel(rf, text=_("Người xem đến từ đâu"), font=(theme.FONT_SEMI, 14), text_color=theme.TEXT, anchor="w").pack(fill="x", padx=4)
        box, self.trtree = _table(rf, ("Nguồn", "Lượt xem", "Tỉ lệ", "Giờ xem", "Xem TB"), (215, 95, 65, 85, 80), height=8)
        box.pack(fill="both", expand=True)

        p = self.pages["Chủ đề & định dạng"] = ctk.CTkFrame(body, fg_color="transparent")
        left = ctk.CTkFrame(p, fg_color="transparent")
        left.pack(side="left", fill="both", expand=True)
        row = ctk.CTkFrame(left, fg_color="transparent")
        row.pack(fill="x")
        ctk.CTkLabel(row, text=_("Chủ đề kênh đã làm"), font=(theme.FONT_SEMI, 14), text_color=theme.TEXT).pack(side="left", padx=4)
        theme.btn(row, _("Khám phá chủ đề đã chọn"), self.discover, height=32).pack(side="right", padx=4, pady=4)
        self.tip_box = ctk.CTkFrame(left, fg_color=theme.GOOD_BG, corner_radius=12)   # gợi ý đáng làm nhất: nổi lên trên bảng
        self.tip_lbl = theme.autowrap(ctk.CTkLabel(self.tip_box, text="", text_color=theme.GOOD, font=(theme.FONT_SEMI, 13), anchor="w", justify="left"))
        self.tip_lbl.pack(fill="x", padx=14, pady=8)
        self._tip_after = row
        box, self.ttree = _table(left, ("Chủ đề", "Cũng gồm", "Số video", "So thường lệ", "% xem", "+Sub", "Hợp kênh", "Đánh giá"),
                                   (170, 300, 90, 125, 75, 65, 100, 100), height=7)
        box.pack(fill="both", expand=True)
        self.ttree.bind("<Double-1>", lambda e: self.discover())
        self.fmt = ctk.CTkTextbox(left, height=130, wrap="word", fg_color="transparent", text_color=theme.TEXT, font=(theme.FONT, 12), border_width=0)
        self.fmt.pack(fill="x", padx=0, pady=(6, 0))   # ô cuộn: cửa sổ thấp vẫn đọc đủ, không bị cắt
        right = ctk.CTkFrame(p, fg_color="transparent")
        right.pack(side="right", fill="both", padx=(10, 0), before=left)   # gói trước bảng trái: cửa sổ hẹp không bị bóp mất
        ctk.CTkLabel(right, text=_("Từ khóa trong thư viện hợp kênh"), font=(theme.FONT_SEMI, 14), text_color=theme.TEXT).pack(anchor="w", padx=4, pady=4)
        box, self.ktree = _table(right, ("Từ khóa", "Điểm", "Dự báo", "Khớp chủ đề"), (190, 60, 100, 190))
        box.pack(fill="both", expand=True)

        page = self.pages["Dành cho kênh"] = ctk.CTkFrame(body, fg_color="transparent")
        self.fy_empty = ctk.CTkFrame(page, fg_color="transparent")   # chưa tìm lần nào: lời mời + nút, thay vì 2 bảng trống
        ctk.CTkLabel(self.fy_empty, text=theme.ICONS["channel"], font=(theme.ICON_FONT, 40), text_color=theme.FAINT).pack(pady=(60, 10))
        ctk.CTkLabel(self.fy_empty, text=_("Bấm 'Tìm cho kênh': NeyKey tìm YouTube theo 3 chủ đề hợp kênh nhất, giữ video ngoại lệ (view ≥ 3× trung vị kênh của nó)."),
                     text_color=theme.MUTED, font=(theme.FONT, 14), wraplength=520, justify="center").pack()
        theme.btn(self.fy_empty, _("Tìm cho kênh (~400 quota)"), self.find_for_you, height=40).pack(pady=16)
        self.fy_empty.pack(fill="both", expand=True)
        p = self.fy_full = ctk.CTkFrame(page, fg_color="transparent")
        self.fy_note = ctk.CTkLabel(p, text="", anchor="w", text_color=theme.MUTED, font=(theme.FONT, 12))
        self.fy_note.pack(fill="x", padx=4)
        box, self.otree = _table(p, ("Ngoại lệ", "Lượt xem", "Kênh", "Sub kênh", "Tiêu đề", "Chủ đề"), (90, 90, 180, 90, 520, 140), height=10)
        box.pack(fill="both", expand=True)
        self.otree.bind("<Double-1>", lambda e: self._open(self.otree, "https://youtu.be/{}"))
        ctk.CTkLabel(p, text=_("Kênh nhỏ đang bứt phá cùng chủ đề (< 100K sub, có video ngoại lệ)"), font=(theme.FONT_SEMI, 14),
                     text_color=theme.TEXT, anchor="w").pack(fill="x", padx=4, pady=(8, 2))
        box, self.ctree = _table(p, ("Kênh", "Sub", "Video ngoại lệ", "Ngoại lệ cao nhất", "Chủ đề"), (300, 90, 150, 175, 200), height=6)
        box.pack(fill="both", expand=True)
        self.ctree.bind("<Double-1>", lambda e: self._open(self.ctree, "https://www.youtube.com/channel/{}"))

        p = self.pages["Tiến trình"] = ctk.CTkFrame(body, fg_color="transparent")
        for k in ("Người đăng ký", "Lượt xem"):
            ctk.CTkLabel(p, text=_(k), font=(theme.FONT_SEMI, 14), text_color=theme.TEXT, anchor="w").pack(fill="x", padx=4, pady=(6, 0))
            cv = charts.canvas(p, 110)   # 2 biểu đồ chia đều chiều cao còn lại: cửa sổ thấp không bị cắt
            cv.pack(fill="both", expand=True, padx=4)
            cv.bind("<Configure>", lambda e: self._draw_charts())
            self.charts[k] = cv
        self.seg.set(_(VIEWS[0]))
        self._show_page(_(VIEWS[0]))

    def _open_key(self):
        self.app.tabs.set(_("Cài đặt"))
        self.app.views["Cài đặt"].show_section(_("API key"))

    def _show_page(self, v):
        for k, f in self.pages.items():
            f.pack_forget()
        self.pages[next(k for k in VIEWS if _(k) == v)].pack(fill="both", expand=True)

    def _open(self, tree, url):
        sel = tree.selection()
        if sel and not sel[0].startswith("_"):
            webbrowser.open(url.format(sel[0]))

    def refresh(self):
        p, con = self.app.profile, self.app.con
        if not p:
            return
        if self.link.get():
            self.link.delete(0, "end")
        hist = channel.history(con, p.id)
        self.title = hist[-1]["title"] if hist else ""
        if hist or p.channel_id:
            self.connect_panel.pack_forget()
            self.summary.pack(fill="x", before=self.seg)
            self.video_area.pack(fill="both", expand=True)
        else:
            self.summary.pack_forget()
            self.video_area.pack_forget()
            self.connect_panel.pack(fill="x", pady=12)
        if p.channel_id:
            self.link.insert(0, self.title or p.channel_id)
        vids, meds = channel.videos(con, p.id)
        last = hist[-1] if hist else {}
        base = hist[0] if hist else None
        for k, col in (("Người đăng ký", "subs"), ("Lượt xem", "views"), ("Video", "videos")):
            v, d = self.tiles[k]
            v.configure(text=f"{last[col]:,}" if last.get(col) is not None else "–")
            if base and base is not last and last.get(col) is not None and base[col] is not None:
                d.configure(text=_("{s:+,} từ {d}", s=last[col] - base[col], d=f"{base['date'][8:10]}/{base['date'][5:7]}"))
            else:
                d.configure(text=_("Tiến trình hiện sau ≥ 2 ngày đồng bộ") if hist else _("Chưa gắn kênh"))
        v, d = self.tiles["View thường lệ / video"]
        cnt = {t: sum(r["type"] == t for r in vids) for t in meds}
        main = "long" if cnt["long"] or not cnt["shorts"] else "shorts"
        v.configure(text=f"{meds[main]:,.0f}" if meds[main] is not None else "–")
        d.configure(text=(_("trung vị {n} video dài", n=cnt["long"]) if main == "long" else _("trung vị {n} Shorts", n=cnt["shorts"]))
                    + (" · " + _("Shorts: {m}", m="–" if meds["shorts"] is None else f"{meds['shorts']:,.0f}") if main == "long" and cnt["shorts"] else "") if vids else "")
        _fill(self.vtree, [(r["video_id"], (r["title"], _("Shorts" if r["type"] == "shorts" else "Video dài") + ("?" if r["type_est"] else ""), f"{r['published_at'][8:10]}/{r['published_at'][5:7]}/{r['published_at'][2:4]}",
                            mmss(r["duration_s"] or 0), r["views"] if r["views"] is not None else "–",
                            x(r["ratio"]) if r["ratio"] is not None else _("Còn mới"), "–" if r["gain_7d"] is None else f"+{r['gain_7d']:,}",
                            mmss(r["avg_view_s"]), "–" if r["avg_view_pct"] is None else f"{r['avg_view_pct']:.0f}%",
                            "–" if r["subs_gained"] is None else r["subs_gained"],
                            r["likes"] if r["likes"] is not None else "–", r["comments"] if r["comments"] is not None else "–"), _tag(r["ratio"]))
                           for r in vids])
        self.tps = channel.topics(vids, channel_title=self.title)
        _fill(self.ttree, [(str(i), (t["topic"], ", ".join(t["also"]), t["videos"], x(t["ratio"]), "–" if t["pct"] is None else f"{t['pct']:.0f}%",
                                     "–" if t["subs"] is None else t["subs"], x(t["fit"]), verdict(t["fit"])), _tag(t["fit"]))
                           for i, t in enumerate(self.tps)])
        fm = channel.formats(vids)
        best = next((t for t in self.tps if (t["fit"] or 0) >= 1.5), None)
        f0 = fm[0] if fm else None
        head = _("→ Nên làm tiếp: {t} ({x} thường lệ).", t=best["topic"], x=x(best["ratio"])) if best else ""
        self.tip_lbl.configure(text=head)
        if head:
            self.tip_box.pack(fill="x", padx=4, pady=(0, 8), after=self._tip_after)
        else:
            self.tip_box.pack_forget()
        tip = " ".join(t for t in (
            _("Hợp kênh = so thường lệ × giữ chân × kéo sub, so với chính kênh (cần Đăng nhập kênh; chưa đăng nhập thì = so thường lệ).") if self.tps else "",
            _("Định dạng '{f}' đang {a} so với {b} khi không có.", f=f0["format"], a=x(f0["with"]), b=x(f0["without"])) if f0 else "") if t)
        self._set_fmt((tip.strip() + "\n\n" if tip.strip() else "") + (_("Định dạng (trung vị so thường lệ, có ↔ không có). Ít video thì chỉ là gợi ý, chưa chắc là nguyên nhân:") + "\n" +
                                 "\n".join(_("• {f}: {a} ({n} video) ↔ {b} ({m} video)", f=f["format"], a=x(f["with"]), n=f["n"], b=x(f["without"]), m=f["n_without"])
                                           for f in fm[:6])) if fm else _("Cần ≥ 4 video trên 3 ngày tuổi để so định dạng."))
        _fill(self.ktree, [(f"_{i}", (k["text"], f"{k['score']:.0f}", (_("Chưa chắc") if k["confidence"] == "Thấp" else label(DIR, k["forecast_dir"])), f"{k['topic']} ({x(k['topic_ratio'])} · {verdict(k['topic_ratio'])})"),
                            ("low" if round(k["topic_ratio"] or 0, 1) < 0.8 else "good" if k["score"] >= 60 else "mid" if k["score"] >= 40 else None))   # chủ đề yếu trên kênh: xám dù điểm cao
                           for i, k in enumerate(channel.matching_keywords(con, p.id, self.tps))])
        self._fill_for_you(*cache_last(con, "channel_for_you", channel.for_you_key(p, self.tps)))
        self.hist, self.vids = hist, vids
        self._fill_analytics(p)
        self._draw_charts()

    def _fill_for_you(self, day, fy):
        if not fy:
            self.fy_full.pack_forget(); self.fy_empty.pack(fill="both", expand=True)
            _fill(self.otree, []); _fill(self.ctree, [])
            return
        self.fy_empty.pack_forget(); self.fy_full.pack(fill="both", expand=True)
        self.fy_note.configure(text=_("Theo chủ đề: {s} · tra ngày {d}. Bấm đúp để mở.", s=", ".join(fy["seeds"]), d=f"{day[8:10]}/{day[5:7]}"))
        _fill(self.otree, [(v["video_id"], (x(v["outlier_x"]), short(v["views"]), v["channel_title"], short(v["channel_subs"]), v["title"], v["topic"]), "good")
                           for v in fy["videos"]])
        _fill(self.ctree, [(c["channel_id"], (c["channel_title"], short(c["subs"]), c["hits"], x(c["best_x"]), c["topic"]), None) for c in fy["channels"]])

    def _fill_analytics(self, p):
        signed = youtube_analytics.signed_in(p.channel_id)
        self.login_btn.configure(text=_("Đăng xuất kênh") if signed else _("Đăng nhập kênh"))
        day, an = channel.analytics(self.app.con, p)
        self.an = an if signed else None
        self.src_note.configure(text=_("Số công khai (API key) + YouTube Analytics của kênh đã đăng nhập. CTR / lượt hiển thị thumbnail: API chưa cho lấy trực tiếp.")
                                if self.an else _("Số công khai lấy bằng API key. Bấm 'Đăng nhập kênh' để có thời gian xem, độ giữ chân, nguồn lượt xem (như YouTube Studio)."))
        tot = (self.an or {}).get("total", {})
        tr = (self.an or {}).get("traffic", [])
        src, bad, med = channel.drop_offs(self.vids, self.an)
        low = {r["insightTrafficSourceType"] for r in src}
        allv = sum(r["views"] for r in tr) or None
        search = next((r["views"] for r in tr if r["insightTrafficSourceType"] == "YT_SEARCH"), 0)
        vals = {"Lượt xem": tot.get("views"), "Giờ xem": None if tot.get("estimatedMinutesWatched") is None else f"{tot['estimatedMinutesWatched'] / 60:,.1f}",
                "Xem TB": mmss(tot.get("averageViewDuration")) if tot else None,
                "% xem TB": None if tot.get("averageViewPercentage") is None else f"{tot['averageViewPercentage']:.0f}%",
                "Sub +/−": None if tot.get("subscribersGained") is None else f"+{tot['subscribersGained']} / −{tot['subscribersLost']}",
                "Từ tìm kiếm YouTube": f"{100 * search / allv:.0f}%" if allv else None}
        for k, v in self.an_tiles.items():
            v.configure(text="–" if vals[k] is None else f"{vals[k]:,}" if isinstance(vals[k], int) else str(vals[k]))
        ev = tot.get("engagedViews")
        self.an_note.configure(text=(_("{a} → {b} (28 ngày; số của YouTube trễ 1–2 ngày) · lấy ngày {d}.", a=self.an["start"][8:10] + "/" + self.an["start"][5:7],
                                       b=self.an["end"][8:10] + "/" + self.an["end"][5:7], d=day[8:10] + "/" + day[5:7])
                                     + (" " + _("Lượt xem có chủ đích (engaged): {e:,}.", e=ev) if ev is not None else "")
                                     + " " + _("Tìm kiếm YouTube cao = khách tìm đúng từ khóa của bạn; thấp = kênh sống nhờ đề xuất, nên chọn từ khóa sát chủ đề hơn.")
                                     + self._type_note())
                                    if self.an else
                                    _("Chưa đăng nhập kênh. Bấm 'Đăng nhập kênh' ở trên, chọn đúng kênh trên trình duyệt rồi bấm Cho phép (gặp 'Google chưa xác minh ứng dụng' thì bấm Nâng cao → Tiếp tục).")
                                    if not signed else _("Đã đăng nhập. Bấm Đồng bộ kênh để lấy số Analytics."))
        warn = self._drop_note(src, bad, med).strip() if self.an else ""
        self.an_warn.configure(text=warn)
        if warn:
            self.an_warn_box.pack(fill="x", padx=4, pady=(6, 0), after=self.an_note)
        else:
            self.an_warn_box.pack_forget()
        _fill(self.trtree, [(f"_{i}", (_(TRAFFIC.get(r["insightTrafficSourceType"], r["insightTrafficSourceType"])), r["views"],
                                       f"{100 * r['views'] / allv:.0f}%" if allv else "–", f"{r['estimatedMinutesWatched'] / 60:.1f}",
                                       mmss(r["estimatedMinutesWatched"] * 60 / r["views"]) if r["views"] else "–"),
                             "low" if r["insightTrafficSourceType"] in low else "good" if r["insightTrafficSourceType"] == "YT_SEARCH" else None)
                            for i, r in enumerate(tr)])

    def _type_note(self):
        rows = [r for r in self.an.get("by_type") or [] if r["views"]]
        return ("\n" + _("Theo loại:") + " " + " · ".join(_("{t} {v:,} lượt, xem TB {s} ({p:.0f}%), +{n} sub", t=_(TYPE.get(r["creatorContentType"], r["creatorContentType"])),
                                                         v=r["views"], s=mmss(r["averageViewDuration"]), p=r["averageViewPercentage"], n=r["subscribersGained"]) for r in rows)) if rows else ""

    def _drop_note(self, src, bad, med):
        out = "".join("\n⚠ " + _("{s}: {n} lượt nhưng chỉ xem TB {t} (cả kênh {a}). Người xem bấm vào rồi thoát: tiêu đề/thumbnail hứa khác nội dung, hoặc 10 giây đầu chưa vào việc.",
                                   s=_(TRAFFIC.get(r["insightTrafficSourceType"], r["insightTrafficSourceType"])), n=r["views"],
                                   t=mmss(r["estimatedMinutesWatched"] * 60 / r["views"]), a=mmss(self.an["total"]["averageViewDuration"])) for r in src)
        out += "".join("\n⚠ " + _("'{v}': view {x} nhưng chỉ xem {p:.0f}% (kênh {m:.0f}%). Giữ tiêu đề kiểu này, sửa phần mở đầu cho khớp.",
                                   v=b["title"][:50], x=x(b["ratio"]), p=b["avg_view_pct"], m=med[b["type"]]) for b in bad)
        return out

    def _set_fmt(self, text):
        self.fmt.configure(state="normal"); self.fmt.delete("1.0", "end"); self.fmt.insert("1.0", text); self.fmt.configure(state="disabled")

    def _draw_charts(self):
        pts = [(r["day"], r["views"]) for r in (self.an or {}).get("daily", [])]
        charts.line(self.an_chart, pts, _("Đăng nhập kênh để xem lượt xem theo ngày."), ymax=max([v for _d, v in pts] + [1]) * 1.15)
        h = self.hist
        for k, col in (("Người đăng ký", "subs"), ("Lượt xem", "views")):
            if k not in self.charts:
                continue   # <Configure> đến khi biểu đồ sau chưa tạo xong
            pts = [(r["date"], r[col]) for r in h if r[col] is not None]
            top, low = max((v for _d, v in pts), default=0), min((v for _d, v in pts), default=0)
            pad = max((top - low) * 0.15, 1)   # trục bám sát số thật: 600 -> 649 phải thấy được, không bị đè dẹt vì trục từ 0
            charts.line(self.charts[k], pts, _("Cần ≥ 2 ngày đồng bộ để vẽ tiến trình. App tự đồng bộ kênh mỗi ngày khi mở."),
                        ymax=top + pad, ymin=max(0, low - pad))

    def sync(self):
        p, text = self.app.profile, self.link.get().strip()
        if not p:
            return self.app.say(_("Chưa có profile. Vào tab Cài đặt tạo profile trước."))
        if not text and not p.channel_id:
            return self.app.say(_("Dán link kênh YouTube của bạn trước."))
        relink = text and text not in (self.title, p.channel_id)
        self.btn.configure(state="disabled")
        self.app.say(_("Đang đồng bộ kênh…"))
        def work(con, say):
            if relink:
                channel.link(con, p, text)
            return channel.sync(con, p)
        def done(o):
            self.btn.configure(state="normal")
            self.app.say(_("Đã đồng bộ '{t}': {n} video.", t=o["title"], n=len(o["list"]))
                         + (" " + _("Analytics: {e}", e=o["analytics_error"]) if o.get("analytics_error") else ""))
            self.refresh()
        def fail(e):
            self.btn.configure(state="normal")
            self.app.say(explain(e))
        self.app.run_bg(work, done, fail)

    def login(self):
        p = self.app.profile
        if not p:
            return self.app.say(_("Chưa có profile. Vào tab Cài đặt tạo profile trước."))
        if youtube_analytics.signed_in(p.channel_id):
            youtube_analytics.logout(p.channel_id)
            self.app.say(_("Đã đăng xuất kênh và thu hồi quyền của NeyKey."))
            return self.refresh()
        if not youtube_analytics.client():
            self.app.tabs.set(_("Cài đặt"))
            self.app.views["Cài đặt"].show_section(_("Đăng nhập kênh"))
            return self.app.say(_("Đang chọn 'OAuth client riêng' mà chưa nhập client. Vào Cài đặt → Đăng nhập kênh: nhập client, hoặc chọn 'Client có sẵn của NeyKey'."))
        self.login_btn.configure(state="disabled")
        self.app.say(_("Đã mở trình duyệt: chọn tài khoản + đúng kênh rồi bấm Cho phép (chờ tối đa 5 phút)…"))
        def work(con, say):
            cid = youtube_analytics.login()
            if p.channel_id and cid != p.channel_id:   # đăng nhập nhầm kênh khác: không gắn số của kênh đó vào profile này
                youtube_analytics.logout(cid)
                raise NeyKeyError(_("Bạn vừa chọn kênh '{t}', không phải kênh của profile này. Bấm Đăng nhập kênh lại; ở bước chọn tài khoản, chọn đúng kênh '{p}' (kênh thương hiệu hiện thành một dòng riêng).",
                                     t=youtube_analytics.last_title.get(cid, cid), p=p.name))
            if not p.channel_id:
                con.execute("UPDATE profiles SET channel_id=? WHERE id=?", (cid, p.id)); con.commit()
                p.channel_id = cid
            return channel.sync(con, p)
        def done(o):
            self.login_btn.configure(state="normal")
            self.app.say(_("Đã đăng nhập kênh '{t}' ✓", t=o["title"]) + (" " + _("Analytics: {e}", e=o["analytics_error"]) if o.get("analytics_error") else ""))
            self.refresh()
            self.seg.set(_("Phân tích")); self._show_page(_("Phân tích"))
        def fail(e):
            self.login_btn.configure(state="normal")
            self.app.say(explain(e))
            self.refresh()
        self.app.run_bg(work, done, fail)

    def find_for_you(self):
        p = self.app.profile
        if not p or not p.channel_id or not self.tps:
            return self.app.say(_("Đồng bộ kênh trước để NeyKey biết kênh làm chủ đề gì."))
        self.fy_btn.configure(state="disabled")
        self.app.say(_("Đang tìm video ngoại lệ + kênh bứt phá theo chủ đề kênh…"))
        tps = self.tps
        def done(fy):
            self.fy_btn.configure(state="normal")
            self.app.say(_("Xong: {n} video ngoại lệ, {c} kênh bứt phá.", n=len(fy["videos"]), c=len(fy["channels"])))
            self.refresh()
            self.seg.set(_("Dành cho kênh")); self._show_page(_("Dành cho kênh"))
        def fail(e):
            self.fy_btn.configure(state="normal")
            self.app.say(explain(e))
        self.app.run_bg(lambda con, say: channel.for_you(con, p, tps), done, fail)

    def discover(self):
        sel = self.ttree.selection()
        if not sel:
            return self.app.say(_("Chọn 1 chủ đề trong bảng trước."))
        d = self.app.views["Khám phá"]
        d.seed.delete(0, "end")
        d.seed.insert(0, self.tps[int(sel[0])]["topic"])
        self.app.tabs.set(_("Khám phá"))
        d.go()
