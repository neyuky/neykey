"""Màn chào lần đầu (chưa có profile): 3 bước ngắn thay cho việc thả người mới vào tab Cài đặt.
1 Kênh của bạn (tạo profile) → 2 API key (bỏ qua được) → 3 Khám phá chủ đề đầu tiên."""
import re, webbrowser
import tkinter as tk
import customtkinter as ctk
from .. import i18n
from ..i18n import _
from ..models import profile as prm
from ..providers import youtube_api
from ..utils import security
from ..utils.errors import explain
from . import theme

KEY_URL = "https://console.cloud.google.com/apis/credentials"
LANGS = ["vi", "en", "es", "pt", "fr", "de", "id", "th", "ja", "ko", "hi", "ru", "it", "tr", "ar"]
COUNTRIES = ["VN", "US", "GB", "CA", "AU", "IN", "ES", "MX", "BR", "FR", "DE", "ID", "TH", "PH", "JP", "KR"]

class Welcome(ctk.CTkFrame):
    def __init__(self, app, step=None):
        super().__init__(app, fg_color=theme.BG, corner_radius=0)
        self.app = app
        self.place(x=0, y=0, relwidth=1, relheight=1)
        self.lift()
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.place(relx=1, x=-24, y=20, anchor="ne")
        lang = self.lang_seg = ctk.CTkSegmentedButton(top, values=["VI", "EN"], height=30, width=96, font=(theme.FONT_SEMI, 12),
                                      command=lambda v: self.app.set_lang(v.lower()))
        lang.set(i18n.LANG.upper()); lang.pack()

        self.box = theme.card(self)
        self.box.place(relx=0.5, rely=0.5, anchor="center")
        rail = ctk.CTkFrame(self.box, fg_color=theme.SEL, corner_radius=12, width=262, height=430)
        rail.pack(side="left", padx=8, pady=8)
        rail.pack_propagate(False)
        brand = ctk.CTkFrame(rail, fg_color="transparent")
        brand.pack(fill="x", padx=24, pady=(30, 12))
        self._logo = theme.logo(48)
        tk.Label(brand, image=self._logo, bg=theme.SEL, bd=0).pack(side="left")
        ctk.CTkLabel(brand, text="NeyKey", font=("Segoe UI Black", 26, "italic"), text_color=theme.TEXT).pack(side="left", padx=12)
        ctk.CTkLabel(rail, text=_("Tìm từ khóa YouTube đang lên"), font=(theme.FONT, 13),
                     text_color=theme.MUTED).pack(anchor="w", padx=24)
        self.dots = ctk.CTkFrame(rail, fg_color="transparent")
        self.dots.pack(fill="x", padx=16, pady=(26, 0))
        self.steps = []
        self.step_names = (_("Kênh của bạn"), _("API key"), _("Thử ngay"))
        for title in self.step_names:
            step_label = ctk.CTkLabel(self.dots, text=title, height=38, corner_radius=9,
                                anchor="w", font=(theme.FONT_SEMI, 14))
            step_label.pack(fill="x", pady=3)
            self.steps.append(step_label)
        theme.discover_art(rail, theme.SEL, small=True).pack(side="bottom", expand=True, pady=(10, 20))
        content = ctk.CTkFrame(self.box, fg_color="transparent")
        content.pack(side="left", padx=(26, 34))
        self.progress = ctk.CTkLabel(content, text="", font=(theme.FONT_SEMI, 13), text_color=theme.ACCENT)
        self.progress.pack(anchor="w", pady=(0, 10))
        self.body = ctk.CTkFrame(content, fg_color="transparent", width=568, height=300)
        self.body.pack()
        self.body.pack_propagate(False)
        self.page = None
        self.go(step or (1 if not prm.list_all(app.con) else 3))

    # ---------- khung chung ----------
    def go(self, n):
        self.n = n
        self.progress.configure(text=_("Bước {n} / 3", n=n))
        for i, step in enumerate(self.steps, start=1):
            marker = "✓" if i < n else f"{i:02}"
            title = self.step_names[i - 1]
            step.configure(text=f"    {marker}     {title}", fg_color=theme.SURF if i == n else "transparent",
                           text_color=theme.ACCENT if i == n else theme.MUTED)
        if self.page:
            self.page.destroy()
        self.page = ctk.CTkFrame(self.body, fg_color="transparent")
        self.page.place(x=24, y=0, relwidth=1, relheight=1)
        theme.ease(self.page, 24, 0, 200, lambda v: self.page.place_configure(x=v))
        (self._step1, self._step2, self._step3)[n - 1](self.page)

    def _title(self, p, title, note):
        ctk.CTkLabel(p, text=title, font=(theme.FONT_SEMI, 22), text_color=theme.TEXT, anchor="w").pack(fill="x")
        ctk.CTkLabel(p, text=note, text_color=theme.MUTED, anchor="w", justify="left", wraplength=560).pack(fill="x", pady=(8, 20))

    def _msg(self, p):
        m = ctk.CTkLabel(p, text="", text_color=theme.BAD, anchor="w", justify="left", wraplength=560)
        m.pack(fill="x", pady=(8, 0))
        return m

    # ---------- 1. tạo profile ----------
    def _step1(self, p):
        self._title(p, _("Kênh của bạn"), _("Đặt tên cho kênh (chỉ để bạn phân biệt) và chọn thị trường: NeyKey tìm từ khóa theo ngôn ngữ + quốc gia này."))
        self.name = ctk.CTkEntry(p, height=40, font=(theme.FONT, 14), placeholder_text=_("Tên kênh, vd Chưa Muộn"))
        self.name.pack(fill="x")
        self.name.bind("<Return>", lambda e: self._create())
        row = ctk.CTkFrame(p, fg_color="transparent"); row.pack(fill="x", pady=(10, 0))
        ctk.CTkLabel(row, text=_("Ngôn ngữ")).pack(side="left", padx=(0, 6))
        self.lang = ctk.CTkComboBox(row, values=LANGS, width=90); self.lang.pack(side="left")
        ctk.CTkLabel(row, text=_("Quốc gia")).pack(side="left", padx=(18, 6))
        self.country = ctk.CTkComboBox(row, values=COUNTRIES, width=90); self.country.pack(side="left")
        self.lang.set("vi" if i18n.LANG == "vi" else "en"); self.country.set("VN" if i18n.LANG == "vi" else "US")
        self.msg = self._msg(p)
        theme.btn(p, _("Tiếp tục"), self._create, height=44, width=158).pack(side="bottom", anchor="e")
        self.name.after(50, self.name.focus_set)

    def _create(self):
        name, lang, country = self.name.get().strip(), self.lang.get().strip().lower(), self.country.get().strip().upper()
        if not name:
            return self.msg.configure(text=_("Nhập tên kênh."))
        if not (re.fullmatch(r"[a-z]{2,3}", lang) and re.fullmatch(r"[A-Z]{2}", country)):
            return self.msg.configure(text=_("Ngôn ngữ là mã 2 chữ (vd vi, en), quốc gia là mã 2 chữ in hoa (vd VN, US)."))
        try:
            prm.create(self.app.con, name, lang, country)
        except Exception as e:
            return self.msg.configure(text=_("Không tạo được profile: {e}", e=e))
        self.app.reload_profiles()
        self.go(3 if security.load_api_key() else 2)

    # ---------- 2. API key ----------
    def _step2(self, p):
        self._title(p, _("YouTube API key (không bắt buộc)"),
                    _("Không có key NeyKey vẫn chạy bằng gợi ý tìm kiếm + Google Trends. Có key (miễn phí, ~5 phút) thì thêm điểm Dễ chen và Độ mới. Hướng dẫn từng bước nằm ở Cài đặt."))
        row = ctk.CTkFrame(p, fg_color="transparent"); row.pack(fill="x")
        self.key = ctk.CTkEntry(row, height=40, show="•", placeholder_text=_("Dán API key")); self.key.pack(side="left", fill="x", expand=True)
        self.key_btn = theme.btn(row, _("Lưu & kiểm tra"), self._save_key, height=40, width=140)
        self.key_btn.pack(side="left", padx=(8, 0))
        theme.btn(p, _("Mở trang lấy key") + "  ↗", lambda: webbrowser.open(KEY_URL), kind="ghost").pack(anchor="w", pady=(10, 0))
        self.msg = self._msg(p)
        theme.btn(p, _("Bỏ qua, làm sau"), lambda: self.go(3), kind="quiet", height=40).pack(side="bottom", anchor="e")

    def _save_key(self):
        v = self.key.get().strip()
        if not v:
            return
        security.save_api_key(v)
        self.key.delete(0, "end")
        self.key_btn.configure(state="disabled")
        self.msg.configure(text=_("Đã lưu key (mã hoá). Đang kiểm tra…"), text_color=theme.MUTED)
        def ok(_r):
            w = self.app.welcome   # màn chào có thể đã được dựng lại
            if w and w.winfo_exists():
                w.go(3)
            self.app.say(_("Key dùng được ✓"))
        def fail(e):
            if self.winfo_exists():
                self.key_btn.configure(state="normal")
                self.msg.configure(text=_("Key chưa dùng được: {e}", e=explain(e)), text_color=theme.BAD)
        self.app.run_bg(lambda con, say: youtube_api.check_key(), ok, fail)

    # ---------- 3. khám phá thử ----------
    def _step3(self, p):
        self._title(p, _("Xong! Thử khám phá chủ đề đầu tiên"),
                    _("Gõ 1 chủ đề kênh bạn hay làm. NeyKey tìm bộ từ khóa liên quan, chấm điểm 0–100 (≥60 là đáng làm) và vẽ xu hướng từng từ."))
        row = ctk.CTkFrame(p, fg_color="transparent"); row.pack(fill="x")
        self.seed = ctk.CTkEntry(row, height=40, font=(theme.FONT, 14), placeholder_text=_("Nhập chủ đề, ví dụ: cô đơn"))
        self.seed.pack(side="left", fill="x", expand=True)
        self.seed.bind("<Return>", lambda e: self._discover(self.seed.get()))
        theme.btn(row, _("Khám phá"), lambda: self._discover(self.seed.get()), height=40, width=130).pack(side="left", padx=(8, 0))
        chips = ctk.CTkFrame(p, fg_color="transparent"); chips.pack(anchor="w", pady=(12, 0))
        lang = getattr(self.app.profile, "language", "vi")
        for w in (("cô đơn", "chữa lành", "nấu ăn ngon") if lang == "vi" else ("lofi music", "home workout", "easy recipes")):
            theme.btn(chips, w, lambda w=w: self._discover(w), kind="ghost", height=34, corner_radius=9).pack(side="left", padx=(0, 8))
        theme.btn(p, _("Vào app, để sau"), lambda: self._discover(""), kind="quiet", height=40).pack(side="bottom", anchor="e")
        self.seed.after(50, self.seed.focus_set)

    def _discover(self, seed):
        self.app.welcome = None
        self.destroy()
        self.app.show("Khám phá", animate=False)
        if seed.strip():
            d = self.app.views["Khám phá"]
            d.seed.delete(0, "end"); d.seed.insert(0, seed.strip()); d.go()
