"""Tab Theo dõi: watchlist (daily refresh), alerts (stage change / new competitor), keyword history."""
import customtkinter as ctk
from ..models import snapshot as snm
from ..tracking import tracker
from ..utils.errors import explain
from ..i18n import _, ALERT, label
from . import theme
from .tabs_discover import ChartPanel, ResultView, score_parts

class TrackingTab(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color="transparent")
        self.app = app
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", pady=(4, 10))
        self.btn = theme.btn(bar, _("Cập nhật danh sách"), self.refresh_remote, height=40)
        self.btn.pack(side="left", padx=(0, 6))
        theme.btn(bar, _("Đánh dấu đã xem"), self.seen, kind="ghost", height=40).pack(side="left", padx=(0, 6))
        self.rows = {}
        self.empty = theme.card(self)
        theme.h2(self.empty, _("Chưa có từ khóa theo dõi")).pack(anchor="w", padx=26, pady=(24, 6))
        ctk.CTkLabel(self.empty, text=_("Chọn từ khóa trong thư viện, rồi bấm Thêm vào Theo dõi để nhận cảnh báo khi xu hướng thay đổi."),
                     text_color=theme.MUTED, wraplength=700, justify="left").pack(anchor="w", padx=26)
        theme.btn(self.empty, _("Mở bộ từ khóa"), lambda: app.tabs.set(_("Bộ từ khóa"))).pack(anchor="w", padx=26, pady=(16, 24))
        self.actions = bar
        self.body = body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True)
        empty = _("Chưa theo dõi từ nào. Ở tab Bộ từ khóa, chọn từ rồi bấm Thêm vào Theo dõi.")
        self.panel = ChartPanel(body, app, empty)
        self.panel.pack(side="right", fill="y", padx=(10, 0))
        left = ctk.CTkFrame(body, fg_color="transparent")
        left.pack(side="left", fill="both", expand=True)
        al = theme.card(left)
        al.pack(side="bottom", fill="x", pady=(10, 0))
        ctk.CTkLabel(al, text=_("Cảnh báo"), anchor="w", font=(theme.FONT_SEMI, 14), text_color=theme.TEXT).pack(fill="x", padx=14, pady=(8, 0))
        self.alerts = ctk.CTkTextbox(al, height=150, fg_color=theme.SURF2, text_color=theme.TEXT, font=(theme.FONT, 12))
        self.alerts.pack(fill="x", padx=8, pady=(0, 8))
        self.view = ResultView(left, self.panel, self.rows.get, lambda iid: self.rows[iid]["text"], empty)
        self.view.pack(fill="both", expand=True)
        self.view.cards.empty_icon = "tracking"
        self.view.switch(bar).pack(side="right", padx=4)
        self.tree = self.view.tree

    def refresh(self):
        self.alerts.configure(state="normal")
        self.alerts.delete("1.0", "end")
        p = self.app.profile
        rows = snm.latest_by_profile(self.app.con, p.id, watchlist_only=True) if p else []
        self.rows.clear()
        self.rows.update((str(r["kid"]), r) for r in rows)
        self.view.fill([(str(r["kid"]), r, r["text"]) for r in rows], str(rows[0]["kid"]) if rows and rows[0]["date"] else None)
        never = sum(r["date"] is None for r in rows)
        self.panel.set_parts(score_parts(rows) + ([(_("Chưa phân tích"), never, theme.PEND)] if never else []))
        if p:
            for a in self.app.con.execute("SELECT type,message,created_at,seen FROM alerts WHERE profile_id=? ORDER BY id DESC LIMIT 100", (p.id,)):
                self.alerts.insert("end", f"{'  ' if a['seen'] else '● '}[{a['created_at'][:10]}] {label(ALERT, a['type']) if a['type'] in ALERT else a['type']}: {a['message']}\n")
        has_alerts = bool(self.alerts.get("1.0", "end").strip())
        if not has_alerts:
            self.alerts.insert("end", _("Chưa có cảnh báo."))
        self.alerts.configure(state="disabled", height=100 if has_alerts else 42)
        if rows or has_alerts:
            self.empty.pack_forget()
            self.actions.pack(fill="x", pady=(4, 10))
            self.body.pack(fill="both", expand=True)
        else:
            self.body.pack_forget()
            self.empty.pack(fill="x", pady=12)

    def refresh_remote(self, silent=False):
        p = self.app.profile
        if not p:
            return
        self.btn.configure(state="disabled")
        def done(res):
            self.btn.configure(state="normal")
            w = tracker.source_warnings(res)
            self.app.say((_("Đã cập nhật {n} từ trong watchlist.", n=len(res)) if res or not silent else "") + ("  ⚠ " + " | ".join(w) if w else ""))
            self.app.refresh_views()
        def fail(exc):
            self.btn.configure(state="normal")
            self.app.say(_("Lỗi: {e}", e=explain(exc)))
        self.app.run_bg(lambda con, say: tracker.update_watchlist(p.id, con, progress=lambda i, n, t: say(_("Theo dõi {i}/{n}: {t}", i=i, n=n, t=t))), done, fail)

    def seen(self):
        if self.app.profile:
            self.app.con.execute("UPDATE alerts SET seen=1 WHERE profile_id=?", (self.app.profile.id,))
            self.app.con.commit()
            self.refresh()
