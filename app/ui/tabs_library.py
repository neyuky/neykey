"""Tab Bộ từ khóa: all keywords of the profile with their latest snapshot; add to watchlist; mark as 'made a video'."""
import customtkinter as ctk
from ..utils.errors import explain
from ..models import keyword as kwm, snapshot as snm
from ..tracking import feedback, tracker
from ..i18n import _
from . import theme
from .tabs_discover import ChartPanel, ResultView, score_parts

class LibraryTab(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.empty = theme.card(self)
        theme.h2(self.empty, _("Thư viện từ khóa đang trống")).pack(anchor="w", padx=26, pady=(24, 6))
        ctk.CTkLabel(self.empty, text=_("Các từ khóa bạn tìm trong Khám phá sẽ được lưu tại đây theo từng hồ sơ."),
                     text_color=theme.MUTED).pack(anchor="w", padx=26)
        theme.btn(self.empty, _("Khám phá"), lambda: app.tabs.set(_("Khám phá"))).pack(anchor="w", padx=26, pady=(16, 24))
        self.actions = bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", pady=(4, 10))
        self.btn = theme.btn(bar, _("Phân tích"), self.analyze, height=40)
        self.btn.pack(side="left", padx=(0, 6))
        theme.btn(bar, _("Thêm vào Theo dõi"), lambda: self.watch(True), kind="ghost", height=40).pack(side="left", padx=(0, 6))
        theme.btn(bar, _("Bỏ theo dõi"), lambda: self.watch(False), kind="ghost", height=40).pack(side="left", padx=(0, 6))
        theme.btn(bar, _("Đánh dấu đã làm video…"), self.mark, kind="ghost", height=40).pack(side="left", padx=(0, 6))
        self.rows = {}
        self.body = body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True)
        self.panel = ChartPanel(body, app, _("Chưa có từ nào. Vào tab Khám phá để tìm bộ từ khóa."))
        self.panel.pack(side="right", fill="y", padx=(10, 0))
        self.view = ResultView(body, self.panel, self.rows.get, lambda iid: self.rows[iid]["text"],
                               _("Chưa có từ nào. Vào tab Khám phá để tìm bộ từ khóa."), multi=True)
        self.view.pack(side="left", fill="both", expand=True)
        self.view.cards.empty_icon = "library"
        self.view.switch(bar).pack(side="right", padx=4)
        self.tree = self.view.tree
        self.note = ctk.CTkLabel(self, text=_("Giữ Ctrl để chọn nhiều từ. Nếu chưa chọn, Phân tích sẽ lấy tối đa 20 từ chưa chấm điểm."),
                                 text_color=theme.MUTED, font=(theme.FONT, 12), anchor="w")
        self.note.pack(fill="x", pady=(6, 0))

    def refresh(self):
        p = self.app.profile
        rows = snm.latest_by_profile(self.app.con, p.id) if p else []
        if rows:
            self.empty.pack_forget()
            self.actions.pack(fill="x", pady=(4, 10))
            self.body.pack(fill="both", expand=True)
            self.note.pack(fill="x", pady=(6, 0))
        else:
            for widget in (self.actions, self.body, self.note):
                widget.pack_forget()
            self.empty.pack(fill="x", pady=12)
        self.rows.clear()
        self.rows.update((str(r["kid"]), r) for r in rows)
        self.view.fill([(str(r["kid"]), r, r["text"]) for r in rows], str(rows[0]["kid"]) if rows and rows[0]["date"] else None)
        never = sum(r["date"] is None for r in rows)
        self.panel.set_parts(score_parts(rows) + ([(_("Chưa phân tích"), never, theme.PEND)] if never else []))

    def analyze(self):
        """Chấm các từ đang chọn; không chọn gì thì 20 từ chưa phân tích, theo thứ tự gợi ý."""
        p = self.app.profile
        if not p:
            return
        sel = set(self._sel())
        rows = snm.latest_by_profile(self.app.con, p.id)
        texts = [r["text"] for r in rows if r["kid"] in sel] if sel else \
                [r["text"] for r in sorted((r for r in rows if r["date"] is None), key=lambda r: r["kid"])][:20]
        if not texts:
            return self.app.say(_("Không còn từ nào chưa phân tích."))
        texts = texts[:20]   # 20 từ ≈ 50s, ~2100 quota
        self.btn.configure(state="disabled")
        def work(con, say):
            res = tracker.analyze_keywords(con, p, texts, progress=lambda i, n, t: say(_("Phân tích {i}/{n}: {t}", i=i, n=n, t=t)))
            return len(texts), tracker.source_warnings(res)
        def done(r):
            self.btn.configure(state="normal")
            self.app.say(_("Xong: phân tích {n} từ.", n=r[0]) + ("  ⚠ " + " | ".join(r[1]) if r[1] else ""))
            self.app.refresh_views()
        def fail(e):
            self.btn.configure(state="normal")
            self.app.say(_("Lỗi: {e}", e=explain(e)))
        self.app.run_bg(work, done, fail)

    def _sel(self):
        return [int(i) for i in self.view.selection()]

    def watch(self, on):
        for k in self._sel():
            kwm.set_watchlist(self.app.con, k, on)
        self.app.refresh_views()

    def mark(self):
        sel = self._sel()
        if not sel:
            return
        vid = ctk.CTkInputDialog(text=_("Nhập video_id của video đã làm:"), title=_("Đánh dấu đã làm")).get_input()
        if vid and vid.strip():
            feedback.mark_made(self.app.con, sel[0], vid)
            self.app.say(_("Đã lưu. Sau 7/30 ngày NeyKey sẽ lấy view thật để đối chiếu dự báo."))
