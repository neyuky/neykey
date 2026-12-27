"""Cửa sổ chính NeyKey: thanh điều hướng bên trái (icon + chữ, dấu chọn xiên), tiêu đề trang, thông báo trượt góc phải dưới,
thanh chạy mỏng khi đang xử lý. Trang: Khám phá | Kênh | Bộ từ khóa | Theo dõi | Cài đặt. UI vi/en (i18n.py), đổi ngay không cần mở lại.
Network work runs in threads (run_bg); each worker opens its own SQLite connection."""
import datetime as dt
import queue, threading, webbrowser
import tkinter as tk
import customtkinter as ctk
from .. import i18n
from ..config import APP_VERSION, GUIDE, load_settings, save_settings
from ..database import connect
from ..i18n import _
from ..models import profile as prm
from .welcome import Welcome
from ..utils.errors import explain
from . import theme
from .tabs_channel import ChannelTab
from .tabs_discover import DiscoverTab
from .tabs_library import LibraryTab
from .tabs_settings import SettingsTab
from .tabs_tracking import TrackingTab

PAGES = (("Khám phá", "discover", DiscoverTab, "Khám phá từ khóa", "Gợi ý YouTube, Google Trends và điểm cơ hội cho kênh của bạn."),
         ("Kênh", "channel", ChannelTab, "Kênh của bạn", "Video nào trúng, người xem đến từ đâu, chủ đề nào hợp kênh nhất."),
         ("Bộ từ khóa", "library", LibraryTab, "Bộ từ khóa", "Mọi từ bạn đã khám phá. Chọn từ để phân tích, theo dõi hoặc đánh dấu đã làm video."),
         ("Theo dõi", "tracking", TrackingTab, "Theo dõi", "Theo dõi biến động hằng ngày và đối thủ mới trong top 10."),
         ("Cài đặt", "settings", SettingsTab, "Cài đặt", "Quản lý hồ sơ, kết nối YouTube và lịch cập nhật."))
UI_LANGS = {"vi": "VI", "en": "EN"}

class NavItem(tk.Canvas):
    """Thanh chọn vát hai nét theo logo, tự thu thành icon khi cửa sổ hẹp."""
    def __init__(self, parent, key, icon, command):
        row = ctk.CTkFrame(parent, height=44, fg_color="transparent")
        row.pack(fill="x", pady=2)
        row.pack_propagate(False)
        super().__init__(row, width=1, height=1, bg=theme.SIDE, highlightthickness=0, takefocus=True, cursor="hand2")
        self.pack(fill="both", expand=True)
        self.key, self.icon = key, icon
        self.selected = False
        self.hover = False
        self.bind("<Configure>", self.redraw)
        for event in ("<Enter>", "<Leave>", "<FocusIn>", "<FocusOut>"):
            self.bind(event, self.redraw)
        for event in ("<Button-1>", "<Return>", "<space>"):
            self.bind(event, lambda e: command(key))

    def redraw(self, event=None):
        if event and event.type in (tk.EventType.Enter, tk.EventType.Leave):
            self.hover = event.type == tk.EventType.Enter
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        compact = w < h * 2
        focus = self.focus_get() is self
        color = theme.MUTED
        if self.selected or self.hover or focus:
            color = theme.ON_PRIMARY if self.selected else theme.TEXT
            fill = theme.PRIMARY if self.selected else theme.HOVER
            cut = h * (.16 if compact else .34)
            end = w - (.1 if compact else .25) * h
            self.create_polygon(0, 0, end, 0, end-cut, h, 0, h, fill=fill, outline="")
            if self.selected:
                self.create_polygon(end+3, 0, w, 0, w-cut, h, end+3-cut, h, fill=theme.BLUE, outline="")
        if focus:
            self.create_rectangle(1, 1, w-2, h-2, outline=theme.ACCENT, dash=(2, 3))
        self.create_text(w*.43 if compact else h*.48, h/2, text=theme.ICONS[self.icon],
                         fill=color, font=(theme.ICON_FONT, -max(1, round(h*.38))))
        if not compact:
            self.create_text(h*1.02, h/2, text=_(self.key), anchor="w", fill=color,
                             font=(theme.FONT_SEMI, -max(1, round(h*.325))))


class Pages:
    """Thay CTkTabview: giữ API .set(tên đã dịch) / .get() mà các tab đang dùng (vd self.app.tabs.set(_("Cài đặt")))."""
    def __init__(self, app):
        self.app, self.cur = app, None

    def get(self):
        return _(self.cur) if self.cur else ""

    def set(self, label):
        key = next((k for k, *_r in PAGES if _(k) == label or k == label), None)
        if key:
            self.app.show(key)

class Toast:
    """Thông báo trượt lên góc phải dưới; tin mới đè tin cũ, tự ẩn sau 5 giây không có tin mới."""
    def __init__(self, parent):
        self.parent = parent
        self.box = ctk.CTkFrame(parent, fg_color=theme.SURF2, corner_radius=12, border_width=1, border_color=theme.LINE)
        self.label = ctk.CTkLabel(self.box, text="", text_color=theme.TEXT, font=(theme.FONT, 12), wraplength=420, justify="left", anchor="w")
        self.label.pack(padx=16, pady=10)
        self._hide_job, self.shown = None, False

    def cget(self, k):
        return self.label.cget(k)

    def configure(self, text=""):
        self.label.configure(text=text)
        if self._hide_job:
            self.parent.after_cancel(self._hide_job); self._hide_job = None
        if not text:
            return self.hide()
        if not self.shown:
            self.shown = True
            self.box.place(relx=1.0, rely=1.0, x=-20, y=60, anchor="se")
            self.box.lift()
            theme.ease(self.box, 60, -20, 180, lambda y: self.box.place_configure(y=y))
        self._hide_job = self.parent.after(5000, self.hide)

    def hide(self):
        self._hide_job = None
        if self.shown:
            self.shown = False
            theme.ease(self.box, -20, 60, 160, lambda y: self.box.place_configure(y=y), self.box.place_forget)

class App(ctk.CTk):
    def __init__(self):
        theme.set_mode(load_settings().get("ui_theme", "dark"))
        ctk.set_appearance_mode("dark" if theme.MODE == "dark" else "light")
        super().__init__(fg_color=theme.BG)
        self.title("NeyKey")
        self.geometry("1240x740")
        self.minsize(1000, 620)
        self.after(0, lambda: self.state("zoomed"))   # bảng nhiều cột + biểu đồ: mở toàn màn hình
        self._icon = theme.logo(64)
        self._iconbitmap_method_called = True   # chặn CustomTkinter tự gắn icon mặc định (nó kiểm cờ này sau 200ms)
        self.iconphoto(True, self._icon)
        self.con = connect()
        self.profile = None
        self._q = queue.Queue()
        self._jobs, self._stale = 0, set()
        self._build_ui()
        self.bind("<Configure>", self._fit, add="+")
        self.after(100, self._poll)
        self.welcome = None if self.profile else Welcome(self)   # lần đầu: màn chào 3 bước thay vì thả vào Cài đặt
        if self.profile and load_settings()["update_mode"] == "on_open":
            self.views["Theo dõi"].refresh_remote(silent=True)
        self.after(3600 * 1000, self._hourly)
        self.after(4000, self.check_update)

    # ---------- khung ----------
    def _build_ui(self):
        theme.apply(self)
        self.configure(fg_color=theme.BG)
        self.side = side = ctk.CTkFrame(self, fg_color=theme.SIDE, corner_radius=0, width=216)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        brand = ctk.CTkFrame(side, fg_color="transparent")
        brand.pack(fill="x", padx=18, pady=(22, 20))
        self._logo = theme.logo(40, bg=theme.SIDE)
        tk.Label(brand, image=self._logo, bg=theme.SIDE, bd=0).pack(side="left")
        self._brand, self._names = brand, names = brand, ctk.CTkFrame(brand, fg_color="transparent")
        names.pack(side="left", padx=10)
        ctk.CTkLabel(names, text="NeyKey", font=("Segoe UI Black", 23, "italic"), text_color=theme.TEXT, height=28, anchor="w").pack(anchor="w")
        ctk.CTkLabel(names, text=_("Từ khóa YouTube đang lên"), font=(theme.FONT, 10), text_color=theme.MUTED, height=16, anchor="w").pack(anchor="w")

        ctk.CTkFrame(side, height=1, fg_color=theme.LINE).pack(fill="x", padx=18, pady=(0, 16))
        self.nav, nav = {}, ctk.CTkFrame(side, fg_color="transparent")
        nav.pack(fill="x", padx=12)
        for key, icon, *_r in PAGES:
            if key == "Cài đặt":
                ctk.CTkFrame(nav, height=1, fg_color=theme.LINE).pack(fill="x", padx=4, pady=12)
            self.nav[key] = NavItem(nav, key, icon, self.show)

        foot = ctk.CTkFrame(side, fg_color="transparent")
        foot.pack(side="bottom", fill="x", padx=12, pady=14)
        self.update_btn = theme.btn(foot, "", None, height=34)   # chỉ hiện khi có bản mới
        self.update_btn.configure(fg_color=theme.GOOD, hover_color=theme.GOOD, text_color=theme.ON_BADGE)
        self._prof_card = prof = theme.card(foot)
        prof.pack(fill="x", pady=(0, 10))
        ctk.CTkLabel(prof, text=_("Kênh đang dùng"), font=(theme.FONT, 11), text_color=theme.MUTED, anchor="w").pack(fill="x", padx=12, pady=(10, 2))
        self.profile_menu = ctk.CTkOptionMenu(prof, values=[_("(chưa có)")], command=self._pick_profile, height=32, dynamic_resizing=False,
                                              fg_color=theme.SURF2, button_color=theme.SURF2, button_hover_color=theme.HOVER,
                                              text_color=theme.TEXT, font=(theme.FONT_SEMI, 13), dropdown_font=(theme.FONT, 13))
        self.profile_menu.pack(fill="x", padx=10, pady=(0, 10))
        row = ctk.CTkFrame(foot, fg_color="transparent")
        row.pack(fill="x")
        self.lang_seg = ctk.CTkSegmentedButton(row, values=list(UI_LANGS.values()), height=30, width=96, font=(theme.FONT_SEMI, 12),
                                               command=lambda v: self.set_lang(next(k for k, x in UI_LANGS.items() if x == v)),
                                               fg_color=theme.SURF2,
                                               unselected_color=theme.SURF2, unselected_hover_color=theme.HOVER)
        self.lang_seg.set(UI_LANGS[i18n.LANG])
        self.lang_seg.pack(side="left")
        self._help = theme.btn(row, theme.ICONS["help"], self.open_guide, kind="ghost", width=34, height=30, font=(theme.ICON_FONT, 13))
        self._help.pack(side="right")
        theme.btn(row, theme.ICONS["theme"], self.toggle_theme, kind="ghost", width=34, height=30, font=(theme.ICON_FONT, 13)).pack(side="right", padx=(0, 6))
        self._ver = ctk.CTkLabel(foot, text=f"v{APP_VERSION}", font=(theme.FONT, 11), text_color=theme.FAINT, anchor="w")
        self._ver.pack(fill="x", pady=(8, 0))
        # bản thu gọn (cửa sổ hẹp): nút kênh + nút đổi ngôn ngữ dạng icon thay cho thẻ profile và VI/EN
        self._mini = ctk.CTkFrame(foot, fg_color="transparent")
        self._prof_btn = theme.btn(self._mini, theme.ICONS["user"], lambda: self._profile_popup(self._prof_btn), kind="ghost", width=44, height=36, font=(theme.ICON_FONT, 15))
        self._prof_btn.pack(pady=(0, 8))
        theme.btn(self._mini, "EN" if i18n.LANG == "vi" else "VI", lambda: self.set_lang("en" if i18n.LANG == "vi" else "vi"),
                  kind="ghost", width=44, height=32, font=(theme.FONT_SEMI, 12)).pack(pady=(0, 8))
        self._mini_help = theme.btn(self._mini, theme.ICONS["help"], self.open_guide, kind="ghost", width=44, height=32, font=(theme.ICON_FONT, 13))
        self._mini_help.pack()
        theme.btn(self._mini, theme.ICONS["theme"], self.toggle_theme, kind="ghost", width=44, height=32, font=(theme.ICON_FONT, 13)).pack(pady=(8, 0))
        self._foot, self._lang_row, self.compact = foot, row, False

        self.main = main = ctk.CTkFrame(self, fg_color=theme.BG, corner_radius=0)
        main.pack(side="left", fill="both", expand=True)
        head = ctk.CTkFrame(main, fg_color="transparent")
        head.pack(fill="x", padx=24, pady=(18, 0))
        self.market = theme.btn(head, "", self._profile_popup, kind="ghost", width=100, height=34, font=(theme.FONT_SEMI, 12))
        self.market.pack(side="right", padx=(12, 0))
        self.title_lbl = ctk.CTkLabel(head, text="", font=(theme.FONT_SEMI, 24), text_color=theme.TEXT, anchor="w", height=34)
        self.title_lbl.pack(fill="x")
        self.sub_lbl = ctk.CTkLabel(head, text="", font=(theme.FONT, 13), text_color=theme.MUTED, anchor="w", height=20)
        self.sub_lbl.pack(fill="x")
        self.progress_slot = ctk.CTkFrame(main, fg_color="transparent", height=3)
        self.progress_slot.pack(fill="x", padx=28, pady=(8, 4))
        self.progress = ctk.CTkProgressBar(self.progress_slot, height=3, corner_radius=2, mode="indeterminate",
                                           progress_color=theme.ACCENT, fg_color=theme.BG)
        self.stage = ctk.CTkFrame(main, fg_color="transparent")
        self.stage.pack(fill="both", expand=True, padx=24, pady=(0, 16))
        self.status = Toast(main)
        self.tabs = Pages(self)
        self.views = {}
        for key, _i, cls, *_r in PAGES:
            self.views[key] = cls(self.stage, self)   # khóa nội bộ giữ tiếng Việt, chữ hiển thị dịch
        self.reload_profiles()
        self.show("Khám phá", animate=False)
        self.update_idletasks()
        if self.winfo_width() > 1:   # dựng lại (đổi ngôn ngữ/chế độ) không có <Configure> mới: tự xét thu gọn
            self.set_compact(theme.unscale(self, self.winfo_width()) < 1220)

    def show(self, key, animate=True):
        """Đổi trang và đánh dấu mục đang mở."""
        for k, item in self.nav.items():
            item.selected = k == key
            item.redraw()
        for v in self.views.values():
            v._neykey_ease = getattr(v, "_neykey_ease", 0) + 1   # huỷ hiệu ứng trượt đang chạy, không thì nó place trang cũ lại
            v.place_forget()
        page = self.views[key]
        self.tabs.cur = key
        if key in self._stale:
            self._stale.discard(key)
            page.refresh()
        title, sub = next((t, s) for k, _i, _c, t, s in PAGES if k == key)
        self.title_lbl.configure(text=_(title))
        self.sub_lbl.configure(text=_(sub))
        self.update_idletasks()
        if animate:
            page.place(x=0, y=14, relwidth=1, relheight=1)
            theme.ease(page, 14, 0, 160, lambda v: page.place_configure(y=v))
        else:
            page.place(x=0, y=0, relwidth=1, relheight=1)

    def _fit(self, e):
        """Dưới 1220 đơn vị thiết kế: sidebar chỉ còn icon, nhường chỗ cho bảng."""
        if e.widget is self:
            on = theme.unscale(self, e.width) < 1220
            if on != self.compact:
                self.set_compact(on)

    def set_compact(self, on):
        self.compact = on
        self.side.configure(width=76 if on else 216)
        for w in (self._prof_card, self._lang_row, self._ver):
            w.pack_forget()
        self._mini.pack_forget()
        if on:
            self._names.pack_forget()
            self._mini.pack()
        else:
            self._names.pack(side="left", padx=10)
            self._prof_card.pack(fill="x", pady=(0, 10)); self._lang_row.pack(fill="x"); self._ver.pack(fill="x", pady=(8, 0))

    def _profile_popup(self, anchor=None):
        """Sidebar thu gọn: chọn kênh bằng menu bật lên ngay cạnh nút."""
        if hasattr(self, "_profile_menu"):
            self._profile_menu.destroy()
        self._profile_menu = m = tk.Menu(self, tearoff=0, bg=theme.SURF, fg=theme.TEXT, activebackground=theme.PRIMARY, activeforeground=theme.ON_PRIMARY, font=(theme.FONT, 11))
        self._profile_choice = tk.StringVar(value=self.profile_menu.get())
        for p in self._profiles:
            label = f"{p.name} ({p.language}/{p.country})"
            m.add_radiobutton(label=label, value=label, variable=self._profile_choice,
                              command=lambda l=label: (self.profile_menu.set(l), self._pick_profile(l)))
        b = anchor or self.market
        m.tk_popup(b.winfo_rootx(), b.winfo_rooty() + b.winfo_height() + 4)

    def busy(self):
        """Có việc nền (không lặng lẽ) đang chạy: kết quả sẽ trả về widget cũ nếu dựng lại giao diện lúc này."""
        return self._jobs > 0

    def _resync_switches(self):
        """Từ chối đổi: đưa các nút VI/EN, Sáng/Tối về đúng trạng thái đang dùng."""
        self.lang_seg.set(UI_LANGS[i18n.LANG])
        w = getattr(self, "welcome", None)
        if w and w.winfo_exists():
            w.lang_seg.set(i18n.LANG.upper())
        s = self.views.get("Cài đặt")
        if s:
            s.ui_lang.set("Tiếng Việt" if i18n.LANG == "vi" else "English")
            s.ui_mode.set(_("Tối") if theme.MODE == "dark" else _("Sáng"))

    def rebuild(self):
        """Dựng lại toàn bộ giao diện (sau khi đổi ngôn ngữ / sáng-tối), giữ profile + trang đang mở."""
        cur = self.tabs.cur
        discover_state = self.views["Khám phá"].display_state()
        settings_group = self.views["Cài đặt"].active_group()
        for w in (self.side, self.main):
            w.destroy()
        self._build_ui()
        self.views["Khám phá"].restore_display(discover_state)
        self.views["Cài đặt"].show_section(self.views["Cài đặt"].groups[settings_group])
        if cur:
            self.show(cur, animate=False)
        if getattr(self, "welcome", None):   # đang ở màn chào (vd vừa đổi VI/EN): dựng lại đúng bước đó bằng ngôn ngữ mới
            n = self.welcome.n
            self.welcome.destroy()
            self.welcome = Welcome(self, n)

    def set_lang(self, lang):
        if lang == i18n.LANG:
            return
        if self.busy():   # việc nền đang chạy sẽ trả kết quả về widget cũ: đợi xong mới dựng lại
            self._resync_switches()
            return self.say(_("Đợi việc đang chạy xong rồi đổi ngôn ngữ."))
        save_settings({**load_settings(), "ui_lang": lang})
        i18n.set_lang(lang)
        self.after(10, self.rebuild)   # dựng lại sau khi nút đổi ngôn ngữ chạy xong callback

    def set_theme(self, mode):
        """Đổi sáng/tối: lưu, đổi bảng màu rồi dựng lại giao diện (giữ trang + profile như đổi ngôn ngữ)."""
        if mode == theme.MODE:
            return
        if self.busy():
            self._resync_switches()
            return self.say(_("Đợi việc đang chạy xong rồi đổi giao diện."))
        save_settings({**load_settings(), "ui_theme": mode})
        theme.set_mode(mode)
        ctk.set_appearance_mode("dark" if mode == "dark" else "light")   # thanh tiêu đề Windows theo chế độ
        self.after(10, self.rebuild)

    def toggle_theme(self):
        self.set_theme("light" if theme.MODE == "dark" else "dark")

    def open_guide(self):
        if not GUIDE.exists():
            return self.say(_("Không thấy file hướng dẫn {f}.", f=GUIDE.name))
        webbrowser.open(GUIDE.as_uri())

    def check_update(self, manual=False, done=None):
        """Mỗi ngày 1 lần khi mở app (hoặc bấm tay trong Cài đặt): có bản mới thì hiện nút xanh ở thanh bên."""
        from ..providers import updates
        today = dt.date.today().isoformat()
        if not manual and load_settings().get("update_checked") == today:
            return
        def ok(new):
            save_settings({**load_settings(), "update_checked": today})
            if new:
                self.update_btn.configure(text=_("Có bản mới v{v} — tải về", v=new["version"]), command=lambda: webbrowser.open(new["url"]))
                self.update_btn.pack(fill="x", pady=(0, 10), before=self._prof_card)
            elif manual:
                self.say(_("Đang là bản mới nhất (v{v}).", v=APP_VERSION))
            if done: done(new)
        def err(e):
            if manual: self.say(explain(e))      # tự kiểm tra lúc mở app mà lỗi mạng: im lặng, mai thử lại
            if done: done(None)
        self.run_bg(lambda con, report: updates.latest(), ok, err, quiet=not manual)

    def _hourly(self):
        """App để mở lâu: mỗi giờ cập nhật nhẹ (Breakout quá 6h, quét thư viện tuần, view video đã làm). Việc đã làm hôm nay thì bỏ qua."""
        tab = self.views["Theo dõi"]
        busy = any(self.views[n].btn.cget("state") == "disabled" for n in ("Theo dõi", "Khám phá"))   # đang chạy việc khác: để giờ sau
        if self.profile and load_settings()["update_mode"] == "on_open" and not busy:
            tab.refresh_remote(silent=True)
        self.after(3600 * 1000, self._hourly)

    def say(self, msg):
        self.status.configure(text=msg)

    def reload_profiles(self):
        ps = prm.list_all(self.con)
        self.profile_menu.configure(values=[f"{p.name} ({p.language}/{p.country})" for p in ps] or [_("(chưa có)")])
        self._profiles = ps
        if ps:
            cur = self.profile.id if self.profile else None
            self.profile = next((p for p in ps if p.id == cur), ps[0])
            self.profile_menu.set(f"{self.profile.name} ({self.profile.language}/{self.profile.country})")
        else:
            self.profile_menu.set(_("(chưa có)"))
        self.refresh_views()

    def _pick_profile(self, label):
        self.profile = next((p for p in self._profiles if label == f"{p.name} ({p.language}/{p.country})"), self.profile)
        self.refresh_views()

    def refresh_views(self):
        """Chỉ nạp lại trang đang xem; trang khác đánh dấu cũ, mở tới mới nạp (Bộ từ khóa ~1000 widget: nạp hết làm đơ vài giây)."""
        if self.profile:
            self.market.configure(text=f"   {self.profile.language.upper()}  ·  {self.profile.country}   ▾   ")
        self._stale = set(self.views)
        if self.tabs.cur in self.views:
            self._stale.discard(self.tabs.cur)
            self.views[self.tabs.cur].refresh()

    def _busy_bar(self, d):
        """Thanh chạy mỏng dưới tiêu đề khi có việc nền (việc lặng lẽ như tự kiểm tra bản mới thì không hiện)."""
        self._jobs = max(0, self._jobs + d)
        if not self.progress.winfo_exists():
            return
        if self._jobs and not self.progress.winfo_ismapped():
            self.progress.place(relx=0, rely=0, relwidth=1, relheight=1); self.progress.start()
        elif not self._jobs and self.progress.winfo_ismapped():
            self.progress.stop(); self.progress.place_forget()

    def run_bg(self, work, on_ok, on_err=None, quiet=False):
        """work(con, report) runs in a thread with its own connection; on_ok(result) / on_err(exc) run on the UI thread."""
        if not quiet:
            self._busy_bar(1)
        def finish(fn):
            def f(arg):
                if not quiet:
                    self._busy_bar(-1)
                fn(arg)
            return f
        def target():
            con = connect()
            try:
                self._q.put((finish(on_ok), work(con, lambda m: self._q.put((self.say, m, None))), None))
            except Exception as e:                     # báo lỗi rõ cho UI, không crash
                self._q.put((finish(on_err or (lambda ex: self.say(explain(ex)))), None, e))
            finally:
                con.close()
        threading.Thread(target=target, daemon=True).start()

    def post(self, fn, arg):
        """Gọi fn(arg) trên luồng UI (an toàn khi gọi từ luồng nền)."""
        self._q.put((fn, arg, None))

    def _poll(self):
        while True:
            try:
                fn, res, err = self._q.get_nowait()
            except queue.Empty:
                break
            try:
                fn(err) if err is not None else fn(res)
            except Exception as e:     # callback lỗi không được làm chết vòng poll (job sau vẫn trả kết quả)
                self.say(_("Lỗi giao diện: {e}", e=explain(e)))
        self.after(100, self._poll)

def run():
    App().mainloop()
