"""Tab Cài đặt: ngôn ngữ giao diện, tạo profile, YouTube API key (hướng dẫn từng bước, che, mã hoá DPAPI, kiểm tra), quota, chế độ cập nhật."""
import re, webbrowser
import customtkinter as ctk
from ..config import APP_VERSION, GUIDE, load_settings, save_settings, YOUTUBE_QUOTA_DAILY
from .. import i18n
from ..i18n import _
from ..models import profile as prm
from ..providers import youtube_analytics, youtube_api
from ..tracking import backtest
from .. import background
from . import theme
from ..utils import security
from ..utils.errors import NeyKeyError, explain

LANGS = ["vi", "en", "es", "pt", "fr", "de", "id", "th", "ja", "ko", "hi", "ru", "it", "tr", "ar"]
COUNTRIES = ["VN", "US", "GB", "CA", "AU", "IN", "ES", "MX", "AR", "CO", "BR", "PT", "FR", "DE", "ID", "TH", "PH", "JP", "KR", "RU", "IT", "TR", "SA"]
UI_LANGS = {"Tiếng Việt": "vi", "English": "en"}
STEPS = (("1. Tạo project", "https://console.cloud.google.com/projectcreate",
          "Đăng nhập Google, đặt tên bất kỳ (vd NeyKey) rồi bấm Create / Tạo."),
         ("2. Bật YouTube Data API v3", "https://console.cloud.google.com/apis/library/youtube.googleapis.com",
          "Chọn đúng project vừa tạo ở thanh trên cùng, bấm Enable / Bật."),
         ("3. Tạo API key", "https://console.cloud.google.com/apis/credentials",
          "Bấm Create credentials → API key, rồi bấm Copy. (Nên bấm Edit key → giới hạn cho YouTube Data API v3.)"))
OAUTH_STEPS = (("1. Chọn / tạo project", "https://console.cloud.google.com/projectcreate",
                "Dùng luôn project chứa API key cũng được. Trước mỗi bước sau, nhìn thanh trên cùng của Google Cloud: phải đúng project này."),
               ("2. Bật YouTube Data API v3", "https://console.cloud.google.com/apis/library/youtube.googleapis.com",
                "Bấm Enable. Đã bật lúc tạo API key thì nút ghi Manage: bỏ qua bước này."),
               ("3. Bật YouTube Analytics API", "https://console.cloud.google.com/apis/library/youtubeanalytics.googleapis.com",
                "Bấm Enable. (Thiếu bước này: đăng nhập được nhưng không có số thời gian xem / giữ chân.)"),
               ("4. Màn hình xin quyền", "https://console.cloud.google.com/auth/overview",
                "Bấm Get started → App name: tên bất kỳ (vd NeyKey), User support email: Gmail của bạn → Next → Audience: chọn External → Next → Contact: Gmail của bạn → tích đồng ý → Create."),
               ("5. Ai được đăng nhập", "https://console.cloud.google.com/auth/audience",
                "Mặc định là Testing: bấm Add users, thêm Gmail sở hữu từng kênh, Save. Testing thì cứ 7 ngày phải đăng nhập lại; muốn khỏi: mục Branding khai trang chủ + chính sách quyền riêng tư + Authorized domain, rồi quay lại đây bấm Publish app."),
               ("6. Tạo OAuth client", "https://console.cloud.google.com/auth/clients/create",
                "Application type: chọn Desktop app (KHÔNG chọn Web application) → Name tuỳ ý → Create. Ở hộp thoại hiện ra bấm Download JSON (hoặc copy Client ID + Client secret) trước khi bấm OK."))
OAUTH_MODES = {"builtin": "Client có sẵn của NeyKey (khuyên dùng)", "own": "OAuth client riêng của tôi"}

class SettingsTab(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.sections = {}
        self.groups = [_("Giao diện"), _("API key"), _("Đăng nhập kênh"), _("Cập nhật"), _("Dự báo")]
        self.navigation = theme.TabBar(self, self.groups, self.show_section)
        self.navigation.pack(fill="x", pady=(0, 16))
        self.outer = outer = ctk.CTkScrollableFrame(self, fg_color="transparent")
        outer.pack(fill="both", expand=True)

        def sec(group, title, note=None):
            """Mỗi mục cài đặt là 1 thẻ: tiêu đề + mô tả mờ + nội dung."""
            c = theme.card(outer)
            self.sections.setdefault(self.groups[group], []).append(c)
            inner = ctk.CTkFrame(c, fg_color="transparent")
            inner.pack(fill="x", padx=20, pady=(14, 16))
            theme.h2(inner, title).pack(anchor="w")
            if note:
                ctk.CTkLabel(inner, text=note, text_color=theme.MUTED, wraplength=760, justify="left", anchor="w").pack(anchor="w", pady=(2, 0))
            return inner

        body = sec(0, _("Giao diện"))
        row = ctk.CTkFrame(body, fg_color="transparent"); row.pack(anchor="w", pady=(8, 0))
        ctk.CTkLabel(row, text=_("Ngôn ngữ giao diện")).pack(side="left", padx=(0, 8))
        self.ui_lang = ctk.CTkOptionMenu(row, values=list(UI_LANGS), command=self.set_ui_lang, width=140)
        self.ui_lang.set(next(k for k, v in UI_LANGS.items() if v == i18n.LANG))
        self.ui_lang.pack(side="left")
        theme.btn(row, _("Mở hướng dẫn cài đặt đầy đủ"), self.open_guide, kind="ghost").pack(side="left", padx=(24, 0))
        row = ctk.CTkFrame(body, fg_color="transparent"); row.pack(anchor="w", pady=(10, 0))
        ctk.CTkLabel(row, text=_("Chế độ màu")).pack(side="left", padx=(0, 8))
        modes = {_("Tối"): "dark", _("Sáng"): "light"}
        self.ui_mode = theme.roomy(ctk.CTkSegmentedButton(row, values=list(modes), command=lambda v: self.app.set_theme(modes[v])))
        self.ui_mode.set(next(k for k, v in modes.items() if v == theme.MODE))
        self.ui_mode.pack(side="left")

        body = sec(0, _("Profile mới"), _("Mỗi kênh YouTube của bạn là 1 profile: từ khóa, theo dõi, số kênh tách riêng."))
        row = ctk.CTkFrame(body, fg_color="transparent"); row.pack(anchor="w", pady=(8, 0))
        self.name = ctk.CTkEntry(row, width=200, placeholder_text=_("Tên kênh, vd Chưa Muộn")); self.name.pack(side="left", padx=4)
        ctk.CTkLabel(row, text=_("Ngôn ngữ")).pack(side="left", padx=(8, 2))
        self.lang = ctk.CTkComboBox(row, values=LANGS, width=80); self.lang.pack(side="left", padx=4)   # gõ được mã khác danh sách
        ctk.CTkLabel(row, text=_("Quốc gia")).pack(side="left", padx=(8, 2))
        self.country = ctk.CTkComboBox(row, values=COUNTRIES, width=80); self.country.pack(side="left", padx=4)
        if i18n.LANG == "en":
            self.lang.set("en"); self.country.set("US")
        ctk.CTkButton(row, text=_("Tạo kênh"), command=self.create, width=110).pack(side="left", padx=8)

        body = sec(1, _("YouTube API key (miễn phí)"),
                   _("Không có key app vẫn chạy (gợi ý + Trends), nhưng thiếu điểm Dễ chen / Độ mới. Lấy key mất khoảng 5 phút, miễn phí, không cần thẻ:"))
        for title, url, hint in STEPS:
            row = ctk.CTkFrame(body, fg_color="transparent"); row.pack(anchor="w", pady=2)
            theme.btn(row, _(title) + "  \u2197", lambda u=url: webbrowser.open(u), kind="ghost", width=230, anchor="w").pack(side="left", padx=4)
            ctk.CTkLabel(row, text=_(hint), wraplength=560, justify="left", anchor="w").pack(side="left", padx=6)
        ctk.CTkLabel(body, text=_("4. Dán key vào ô dưới rồi bấm Lưu & kiểm tra."), anchor="w").pack(anchor="w", padx=4, pady=(4, 0))
        row = ctk.CTkFrame(body, fg_color="transparent"); row.pack(anchor="w", pady=4)
        self.key = ctk.CTkEntry(row, width=360, show="•", placeholder_text=_("Dán API key")); self.key.pack(side="left", padx=4)
        self.key_btn = ctk.CTkButton(row, text=_("Lưu & kiểm tra"), command=self.save_key, width=120)
        self.key_btn.pack(side="left", padx=4)
        self.keyinfo = ctk.CTkLabel(body, text="", anchor="w"); self.keyinfo.pack(anchor="w", padx=4)
        ctk.CTkLabel(body, text=_("Key được mã hóa theo tài khoản Windows. Quota hiển thị là ước tính của NeyKey."),
                     wraplength=760, justify="left", anchor="w", text_color=theme.MUTED).pack(anchor="w", padx=4)

        body = sec(2, _("Đăng nhập kênh (thời gian xem, giữ chân, nguồn lượt xem)"),
                   _("NeyKey chỉ xin quyền ĐỌC số liệu kênh, không đăng/sửa/xoá gì. Chỉ chủ kênh (hoặc người quản lý kênh) đăng nhập được. "
                     "Đăng nhập ở tab Kênh, mỗi profile 1 kênh."))
        self.oauth_mode = ctk.CTkSegmentedButton(body, values=[_(v) for v in OAUTH_MODES.values()], command=self.pick_oauth_mode)
        theme.roomy(self.oauth_mode)
        self.oauth_mode.pack(anchor="w", padx=4, pady=6)
        self.ocinfo = ctk.CTkLabel(body, text="", wraplength=760, justify="left", anchor="w"); self.ocinfo.pack(anchor="w", padx=4)
        self.own_box = ctk.CTkFrame(body, fg_color="transparent")
        ctk.CTkLabel(self.own_box, text=_("Tự tạo client trong Google Cloud của bạn (~10 phút, miễn phí). Dùng khi muốn tách hẳn khỏi client chung, "
                                          "hoặc client chung đã đủ 100 người dùng."), wraplength=760, justify="left", anchor="w").pack(anchor="w", padx=4)
        for title, url, hint in OAUTH_STEPS:
            row = ctk.CTkFrame(self.own_box, fg_color="transparent"); row.pack(anchor="w", pady=2)
            theme.btn(row, _(title) + "  \u2197", lambda u=url: webbrowser.open(u), kind="ghost", width=230, anchor="w").pack(side="left", padx=4)
            ctk.CTkLabel(row, text=_(hint), wraplength=560, justify="left", anchor="w").pack(side="left", padx=6)
        ctk.CTkLabel(self.own_box, text=_("7. Nhập vào NeyKey: chọn file JSON vừa tải, HOẶC dán 2 ô rồi bấm Lưu & kiểm tra. NeyKey hỏi Google ngay xem client có đúng không."),
                     wraplength=760, justify="left", anchor="w").pack(anchor="w", padx=4, pady=(4, 0))
        row = ctk.CTkFrame(self.own_box, fg_color="transparent"); row.pack(anchor="w", pady=4)
        ctk.CTkButton(row, text=_("Chọn file JSON…"), command=self.load_oauth_file, width=130).pack(side="left", padx=4)
        self.oc_id = ctk.CTkEntry(row, width=300, placeholder_text=_("Client ID")); self.oc_id.pack(side="left", padx=4)
        self.oc_sec = ctk.CTkEntry(row, width=190, show="•", placeholder_text=_("Client secret")); self.oc_sec.pack(side="left", padx=4)
        self.oc_btn = ctk.CTkButton(row, text=_("Lưu & kiểm tra"), command=self.save_oauth, width=120); self.oc_btn.pack(side="left", padx=4)
        row = ctk.CTkFrame(self.own_box, fg_color="transparent"); row.pack(anchor="w", pady=(0, 4))
        self.oc_del = theme.btn(row, _("Xoá client riêng"), self.remove_oauth, kind="ghost", width=130); self.oc_del.pack(side="left", padx=4)
        ctk.CTkLabel(row, text=_("8. Sang tab Kênh: kênh đang đăng nhập bằng client cũ vẫn chạy; muốn chuyển hẳn sang client mới thì bấm Đăng xuất kênh rồi Đăng nhập kênh."),
                     wraplength=560, justify="left", anchor="w").pack(side="left", padx=6)

        body = sec(3, _("Cập nhật"))
        self.mode = ctk.CTkOptionMenu(body, values=[_("Khi mở app"), _("Chỉ khi tôi bấm Cập nhật")], command=self.set_mode, width=240)
        self.mode.pack(anchor="w", pady=(8, 0))
        self.bg_var = ctk.BooleanVar(value=False)
        self.bg_chk = ctk.CTkCheckBox(body, text=_("Tự cập nhật mỗi ngày lúc 9h, kể cả khi không mở app (máy tắt lúc 9h thì chạy khi bật máy)"),
                                      variable=self.bg_var, command=self.toggle_background)
        self.bg_chk.pack(anchor="w", pady=(8, 0))
        ctk.CTkLabel(body, text=_("Dùng Windows Task Scheduler của tài khoản này, không cần quyền admin. Có cảnh báo mới thì hiện thông báo nhỏ góc phải dưới."),
                     text_color=theme.MUTED, wraplength=760, justify="left", anchor="w").pack(anchor="w", padx=4)
        def init_bg(con, report):
            on = background.scheduled()
            if on:
                background.schedule(True)   # cập nhật đường dẫn exe (app vừa bị chép/chuyển thư mục)
            return on
        self.app.run_bg(init_bg, self.bg_var.set, lambda e: None, quiet=True)

        row = ctk.CTkFrame(body, fg_color="transparent"); row.pack(anchor="w", pady=(8, 0))
        ctk.CTkLabel(row, text=_("Phiên bản v{v}", v=APP_VERSION)).pack(side="left", padx=(0, 10))
        self.upd_btn = ctk.CTkButton(row, text=_("Kiểm tra bản mới"), width=160, command=self.check_update)
        self.upd_btn.pack(side="left")

        body = sec(4, _("Độ chính xác dự báo (backtest)"))
        self.bt = ctk.CTkLabel(body, text="", wraplength=760, justify="left", anchor="w"); self.bt.pack(anchor="w", padx=4)

        self.show_section(self.groups[0])

    def active_group(self):
        return self.groups.index(self.navigation.get())

    def show_section(self, title):
        if self.navigation.get() != title:
            self.navigation.set(title)
        for card in self.outer.winfo_children():
            card.pack_forget()
        for card in self.sections[title]:
            card.pack(fill="x", padx=(0, 10), pady=(0, 12))
        self.outer._parent_canvas.yview_moveto(0)

    def refresh(self):
        k = security.load_api_key()
        self.keyinfo.configure(text=(_("Key: {k} · quota còn khoảng {q}/{t} hôm nay (ước tính; Google reset lúc 0h giờ Mỹ Thái Bình Dương ≈ 14–15h giờ VN)", k=security.mask(k), q=youtube_api.quota_remaining(), t=YOUTUBE_QUOTA_DAILY)
                                     if k else _("Chưa có key — Autocomplete và Trends vẫn chạy, nhưng thiếu điểm Dễ chen / Độ mới.")))
        self.mode.set(_("Khi mở app") if load_settings()["update_mode"] == "on_open" else _("Chỉ khi tôi bấm Cập nhật"))
        m, own = youtube_analytics.mode(), youtube_analytics.own_client()
        self.oauth_mode.set(_(OAUTH_MODES[m]))
        self.oauth_mode.configure(state="normal" if youtube_analytics.BUILTIN else "disabled")
        p = self.app.profile
        tc = youtube_analytics.token_client(p.channel_id) if p and p.channel_id else None
        self.ocinfo.configure(text=(_("Không cần làm gì thêm: sang tab Kênh bấm 'Đăng nhập kênh'. Client chung có giới hạn 100 tài khoản Google; "
                                      "màn hình 'Google chưa xác minh ứng dụng' là bình thường: bấm Nâng cao → Tiếp tục.") if m == "builtin" else
                                    _("Đang dùng client riêng {c} (mã hoá theo tài khoản Windows).", c=security.mask(own[0])) if own else
                                    _("Chưa có client riêng: làm 7 bước dưới."))
                                   + ("\n" + _("Kênh của profile '{p}' đang đăng nhập bằng {k}.", p=p.name, k=_("client có sẵn") if tc == "builtin" else _("client riêng"))
                                      if tc else ""))
        if m == "own":
            self.own_box.pack(anchor="w", fill="x", after=self.ocinfo)
        else:
            self.own_box.pack_forget()
        self.oc_del.configure(state="normal" if own else "disabled")
        b = backtest.run(self.app.con)
        conf = " · ".join(_("tin cậy {c}: đúng {h}% ({n} từ)", c=_(c), h=h, n=n) for c, (n, h) in sorted(b["by_conf"].items())) if b else ""
        self.bt.configure(text=_("Giấu 30 ngày cuối của {n} đường Trends đã tra, dự báo lại rồi so với thật: đúng hướng {h}% "
                                 "(đoán bừa 'đi ngang' cho mọi từ: {f}%), số thật nằm trong khoảng dự báo {i}%. {c}", n=b["n"], h=b["hit"], f=b["flat"], i=b["inside"], c=conf)
                         if b else _("Chưa đủ dữ liệu: cần từ có ≥ 3 tháng số Trends (bấm Khám phá vài từ trước)."))

    def set_ui_lang(self, label):
        self.app.set_lang(UI_LANGS[label])

    def create(self):
        name, lang, country = self.name.get().strip(), self.lang.get().strip().lower(), self.country.get().strip().upper()
        if not name:
            return self.app.say(_("Nhập tên kênh."))
        if not (re.fullmatch(r"[a-z]{2,3}", lang) and re.fullmatch(r"[A-Z]{2}", country)):
            return self.app.say(_("Ngôn ngữ là mã 2 chữ (vd vi, en), quốc gia là mã 2 chữ in hoa (vd VN, US)."))
        try:
            prm.create(self.app.con, name, lang, country)
        except Exception as e:
            return self.app.say(_("Không tạo được profile: {e}", e=e))
        self.name.delete(0, "end")
        self.app.reload_profiles()
        self.app.say(_("Đã tạo profile {n}.", n=name))

    def save_key(self):
        v = self.key.get().strip()
        if not v:
            return
        security.save_api_key(v)
        self.key.delete(0, "end")
        self.refresh()
        self.key_btn.configure(state="disabled")
        self.app.say(_("Đã lưu key (mã hoá). Đang kiểm tra…"))
        def done(_r):
            self.key_btn.configure(state="normal"); self.refresh()
            self.app.say(_("Key dùng được ✓"))
        def fail(e):
            self.key_btn.configure(state="normal"); self.refresh()
            self.app.say(_("Key chưa dùng được: {e}", e=explain(e)))
        self.app.run_bg(lambda con, say: youtube_api.check_key(), done, fail)

    def toggle_background(self):
        on = self.bg_var.get()
        self.bg_chk.configure(state="disabled")
        def ok(_r):
            self.bg_chk.configure(state="normal")
            self.app.say(_("Đã bật tự cập nhật mỗi ngày lúc 9h.") if on else _("Đã tắt tự cập nhật hằng ngày."))
        def fail(e):
            self.bg_chk.configure(state="normal"); self.bg_var.set(not on)
            self.app.say(explain(e))
        self.app.run_bg(lambda con, report: background.schedule(on), ok, fail)

    def check_update(self):
        self.upd_btn.configure(state="disabled")
        self.app.check_update(manual=True, done=lambda new: self.upd_btn.configure(state="normal"))

    def open_guide(self):
        if not GUIDE.exists():
            return self.app.say(_("Không thấy file hướng dẫn {f}.", f=GUIDE.name))
        webbrowser.open(GUIDE.as_uri())

    def pick_oauth_mode(self, label):
        m = next(k for k, v in OAUTH_MODES.items() if _(v) == label)
        youtube_analytics.set_mode(m)
        self.refresh()
        self.app.say(_("Đăng nhập kênh mới sẽ dùng: {m}.", m=label))

    def load_oauth_file(self):
        from tkinter import filedialog
        path = filedialog.askopenfilename(title=_("Chọn file client_secret….json"), filetypes=[("JSON", "*.json")])
        if not path:
            return
        try:
            cid, sec = youtube_analytics.read_client_file(path)
        except NeyKeyError as e:
            return self.app.say(str(e))
        self.oc_id.delete(0, "end"); self.oc_id.insert(0, cid)
        self.oc_sec.delete(0, "end"); self.oc_sec.insert(0, sec)
        self.save_oauth()

    def save_oauth(self):
        cid, sec = self.oc_id.get(), self.oc_sec.get()
        self.oc_btn.configure(state="disabled")
        def done(checked):
            self.oc_btn.configure(state="normal")
            self.oc_id.delete(0, "end"); self.oc_sec.delete(0, "end")
            self.refresh()
            self.app.say(_("Client hợp lệ ✓ Đã lưu (mã hoá). Vào tab Kênh bấm 'Đăng nhập kênh'.") if checked else
                         _("Đã lưu (mã hoá) nhưng chưa kiểm tra được vì mất mạng. Google sẽ báo lúc đăng nhập nếu client sai."))
        def fail(e):
            self.oc_btn.configure(state="normal")
            self.app.say(explain(e))
        self.app.run_bg(lambda con, say: youtube_analytics.save_client(cid, sec), done, fail)

    def remove_oauth(self):
        youtube_analytics.remove_own_client()
        self.refresh()
        self.app.say(_("Đã xoá client riêng, quay về client có sẵn. Kênh đã đăng nhập bằng client riêng cần Đăng nhập kênh lại."))

    def set_mode(self, label):
        save_settings({**load_settings(), "update_mode": "on_open" if label == _("Khi mở app") else "manual"})
