"""Ngôn ngữ thiết kế NeyKey: nền xanh đêm, màu chủ đạo xanh dương của icon, 3 màu tín hiệu (xanh ngọc = đang lên, vàng = cân nhắc,
đỏ san hô = đang xuống). Bảng màu tách theo chế độ (dark/light): set_mode() đổi màu rồi App.rebuild() dựng lại giao diện.
Icon chữ N vẽ bằng code (không cần file ảnh/PIL); icon điều hướng dùng font Segoe MDL2 Assets có sẵn trong Windows 10/11."""
import tkinter as tk
from tkinter import PhotoImage, ttk
import tkinter.font as tkfont
import customtkinter as ctk

PALETTES = {
    "dark": dict(BG="#0b0f17", SIDE="#0e1420", SURF="#131a26", SURF2="#1b2434", LINE="#253147", HOVER="#1f2a3d",
                 PRIMARY="#2b7bd4", PRIMARY_HOVER="#2367b3", ACCENT="#5eb0ff", TEXT="#e9eef7", MUTED="#8b97ab", FAINT="#5f6b80",
                 GOOD="#2dd4a7", MID="#fbbf24", BAD="#f87171", LOW="#7c8696", PEND="#3a4456",
                 GOOD_BG="#0f3a33", MID_BG="#3a3013", BAD_BG="#3d1f24", FILL="#16304f", ON_PRIMARY="#ffffff", NODATA="#5b6b85", SEL="#1c2f47", ON_BADGE="#0b1220"),
    # Sáng: nền xám-xanh rất nhạt, thẻ trắng; màu tín hiệu đậm hơn bản tối để chữ xanh/vàng/đỏ trên nền trắng vẫn đọc được.
    "light": dict(BG="#f4f6fa", SIDE="#ffffff", SURF="#ffffff", SURF2="#f1f4f9", LINE="#dde3ec", HOVER="#e9eef6",
                  PRIMARY="#2b7bd4", PRIMARY_HOVER="#2367b3", ACCENT="#2b7bd4", TEXT="#141c2b", MUTED="#5a6578", FAINT="#8c96a8",
                  GOOD="#0a8f6d", MID="#c27c00", BAD="#e04848", LOW="#8a93a3", PEND="#c9d1de",
                  GOOD_BG="#ddf5ee", MID_BG="#fff3d6", BAD_BG="#fde4e4", FILL="#dbe9fa", ON_PRIMARY="#ffffff", NODATA="#9aa6b8", SEL="#e3eefc", ON_BADGE="#ffffff"),
}
MODE = "dark"
FONT = "Segoe UI"
FONT_SEMI = "Segoe UI Semibold"
ICON_FONT = "Segoe MDL2 Assets"
ICONS = {"discover": "\uE721", "channel": "\uE714", "library": "\uE8F1", "tracking": "\uEA8F", "settings": "\uE713",
         "help": "\uE897", "globe": "\uE774", "update": "\uE895", "user": "\uE77B", "theme": "\uE706"}
BG = SIDE = SURF = SURF2 = LINE = HOVER = PRIMARY = PRIMARY_HOVER = ACCENT = TEXT = MUTED = FAINT = None
GOOD = MID = BAD = LOW = PEND = GOOD_BG = MID_BG = BAD_BG = FILL = ON_PRIMARY = None

def set_mode(mode):
    global MODE
    MODE = mode if mode in PALETTES else "dark"
    globals().update(PALETTES[MODE])
set_mode("dark")

def ease(widget, frm, to, ms, step, done=None, frames=12):
    """Hiệu ứng nhẹ: chạy step(giá trị) từ frm tới to trong ms (ease-out), không chặn giao diện.
    Hiệu ứng mới trên cùng widget huỷ hiệu ứng cũ (bấm nhanh liên tiếp không bị vị trí cũ đè lên)."""
    gen = widget._neykey_ease = getattr(widget, "_neykey_ease", 0) + 1
    def tick(i):
        if not widget.winfo_exists() or widget._neykey_ease != gen:
            return
        t = i / frames
        step(frm + (to - frm) * (1 - (1 - t) ** 3))
        if i < frames:
            widget.after(max(1, ms // frames), tick, i + 1)
        elif done:
            done()
    tick(1)

def unscale(widget, px):
    """Pixel thật (winfo_*) -> đơn vị thiết kế: place()/width của CustomTkinter tự nhân tỉ lệ DPI, không đổi thì lệch ở màn 125%/150%."""
    return px / ctk.ScalingTracker.get_widget_scaling(widget)

def roomy(seg, pad=14):
    """CTkSegmentedButton mặc định ôm sát chữ, nhìn chật: nới mỗi nút thêm lề 2 bên + bo tròn mềm hơn. Trả lại seg."""
    f = tkfont.Font(root=seg, font=seg.cget("font") if isinstance(seg.cget("font"), tuple) else (FONT, 13))
    seg.configure(corner_radius=10, border_width=3)
    for v, b in seg._buttons_dict.items():   # shortcut: thuộc tính nội bộ CTk 5.2, đổi bản CTk thì kiểm tra lại
        b.configure(width=unscale(seg, f.measure(v)) + 2 * pad)
    return seg

def autowrap(label, pad=12, cap=1000):
    """Chữ dài xuống dòng theo bề rộng thật (label phải pack fill="x"); cap: dòng quá dài khó đọc nên tối đa ~1000."""
    def fit(e):
        w = int(min(cap, max(200, unscale(label, e.width) - pad)))
        if label.cget("wraplength") != w:
            label.configure(wraplength=w)
    tk.Misc.bind(label, "<Configure>", fit, add="+")   # khung ngoài; CTkLabel.bind gắn vào chữ bên trong -> tự co mãi (treo app)
    return label

def card(parent, **kw):
    return ctk.CTkFrame(parent, fg_color=SURF, corner_radius=16, border_width=1, border_color=LINE, **kw)

def h2(parent, text):
    return ctk.CTkLabel(parent, text=text, font=(FONT_SEMI, 15), text_color=TEXT, anchor="w")

def btn(parent, text, command, kind="primary", **kw):
    """kind: primary (xanh đặc) | ghost (nền nhạt) | quiet (chỉ chữ)."""
    style = {"primary": dict(fg_color=PRIMARY, hover_color=PRIMARY_HOVER, text_color=ON_PRIMARY),
             "ghost": dict(fg_color=SURF2, hover_color=HOVER, text_color=TEXT, border_width=1, border_color=LINE),
             "quiet": dict(fg_color="transparent", hover_color=HOVER, text_color=MUTED)}[kind]
    return ctk.CTkButton(parent, text=text, command=command, height=kw.pop("height", 36), corner_radius=kw.pop("corner_radius", 10),
                         font=kw.pop("font", (FONT_SEMI, 13)), **{**style, **kw})

def ctk_defaults():
    """Kiểu mặc định cho mọi widget CustomTkinter không tự đặt màu (2 ô [sáng, tối] đặt cùng 1 màu: NeyKey tự quản chế độ)."""
    t = ctk.ThemeManager.theme
    both = lambda c: [c, c]
    t["CTkButton"].update(fg_color=both(PRIMARY), hover_color=both(PRIMARY_HOVER), text_color=both(ON_PRIMARY), corner_radius=10)
    t["CTkEntry"].update(fg_color=both(SURF2), border_color=both(LINE), text_color=both(TEXT), placeholder_text_color=both(FAINT), corner_radius=10)
    t["CTkOptionMenu"].update(fg_color=both(SURF2), button_color=both(SURF2), button_hover_color=both(HOVER), text_color=both(TEXT), corner_radius=10)
    t["CTkComboBox"].update(fg_color=both(SURF2), border_color=both(LINE), button_color=both(LINE), button_hover_color=both(HOVER), text_color=both(TEXT))
    t["CTkSegmentedButton"].update(fg_color=both(SURF2), selected_color=both(PRIMARY), selected_hover_color=both(PRIMARY_HOVER),
                                   unselected_color=both(SURF2), unselected_hover_color=both(HOVER), text_color=both(TEXT))
    t["CTkCheckBox"].update(fg_color=both(PRIMARY), hover_color=both(PRIMARY_HOVER), border_color=both(MUTED), text_color=both(TEXT), checkmark_color=both(ON_PRIMARY))
    t["CTkLabel"].update(text_color=both(TEXT))
    t["CTkFrame"].update(fg_color=both(SURF), top_fg_color=both(SURF2), border_color=both(LINE))
    t["CTkScrollableFrame"].update(label_fg_color=both(SURF2))
    t["CTkScrollbar"].update(button_color=both(LINE), button_hover_color=both(FAINT))
    t["CTkTextbox"].update(fg_color=both(SURF2), border_color=both(LINE), text_color=both(TEXT), scrollbar_button_color=both(LINE))
    t["CTkProgressBar"].update(fg_color=both(SURF2), progress_color=both(ACCENT))
    t["DropdownMenu"].update(fg_color=both(SURF2), hover_color=both(HOVER), text_color=both(TEXT))
    t["CTkToplevel"].update(fg_color=both(BG))

def apply(root):
    """Bảng ttk (không theo theme của CustomTkinter) -> nền theo bảng màu, dòng cao, chọn = xanh chủ đạo."""
    ctk_defaults()
    st = ttk.Style(root)
    st.theme_use("clam")
    st.configure("Treeview", background=SURF, fieldbackground=SURF, foreground=TEXT, rowheight=32, borderwidth=0, font=(FONT, 10),
                 bordercolor=SURF, lightcolor=SURF, darkcolor=SURF)
    st.map("Treeview", background=[("selected", PRIMARY)], foreground=[("selected", "#ffffff")])
    st.configure("Treeview.Heading", background=SURF2, foreground=MUTED, relief="flat", borderwidth=0, padding=(6, 6), font=(FONT, 10, "bold"))
    st.map("Treeview.Heading", background=[("active", LINE)])
    for o in ("Horizontal.TScrollbar", "Vertical.TScrollbar"):
        st.configure(o, background=LINE, troughcolor=SURF, bordercolor=SURF, arrowcolor=MUTED, lightcolor=LINE, darkcolor=LINE)
        st.map(o, background=[("active", PRIMARY)])

def _hex(c):
    return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))

def logo(size, bg=None):
    """Icon NeyKey: ô vuông bo góc xanh (đậm dần xuống dưới) + khung trắng bên trong hở góc trên phải, đường xu hướng ↗
    phóng ra (từ khóa đang lên). Khử răng cưa 3x3. bg=None: góc trong suốt."""
    top, bot, white = _hex("#5eb0ff"), _hex("#2b7bd4"), (255, 255, 255)   # màu icon cố định, không theo chế độ sáng/tối
    back = _hex(bg) if bg else None
    def rbox(x, y, a, b, r):   # trong hình vuông bo góc [a,b]x[a,b], bán kính góc r
        if not (a <= x <= b and a <= y <= b):
            return False
        dx, dy = max(a + r - x, 0, x - (b - r)), max(a + r - y, 0, y - (b - r))
        return dx * dx + dy * dy <= r * r
    inside_box = lambda x, y: rbox(x, y, 0, 1, 0.22)
    def seg(x, y, x1, y1, x2, y2, hw):   # gần đoạn thẳng trong khoảng hw
        vx, vy = x2 - x1, y2 - y1
        t = max(0, min(1, ((x - x1) * vx + (y - y1) * vy) / (vx * vx + vy * vy)))
        return (x - x1 - t * vx) ** 2 + (y - y1 - t * vy) ** 2 <= hw * hw
    def tri(x, y, p, q, r):
        d = lambda a, b, c: (a[0] - c[0]) * (b[1] - c[1]) - (b[0] - c[0]) * (a[1] - c[1])
        s1, s2, s3 = d((x, y), p, q), d((x, y), q, r), d((x, y), r, p)
        return not ((s1 < 0 or s2 < 0 or s3 < 0) and (s1 > 0 or s2 > 0 or s3 > 0))
    def in_n(x, y):
        ring = rbox(x, y, 0.2, 0.8, 0.17) and not rbox(x, y, 0.3, 0.7, 0.09)
        if ring and x > 0.54 and y < 0.46:   # khung hở ở góc trên phải cho mũi tên đi ra
            ring = False
        pts = ((0.38, 0.62), (0.50, 0.50), (0.57, 0.57), (0.71, 0.31))   # đường xu hướng zigzag đi lên
        arrow = any(seg(x, y, *pts[i], *pts[i + 1], 0.045) for i in range(3)) or tri(x, y, (0.84, 0.16), (0.60, 0.22), (0.78, 0.40))
        return ring or arrow
    img = PhotoImage(width=size, height=size)
    rows, alpha = [], []
    for py in range(size):
        row, arow = [], []
        for px in range(size):
            box = ink = 0
            for sy in (1, 3, 5):
                for sx in (1, 3, 5):
                    x, y = (px + sx / 6) / size, (py + sy / 6) / size
                    if inside_box(x, y):
                        box += 1
                        ink += in_n(x, y)
            g = py / max(size - 1, 1)
            base = tuple(round(top[i] * (1 - g) + bot[i] * g) for i in range(3))
            col = tuple(round(base[i] * (box - ink) / 9 + white[i] * ink / 9) for i in range(3)) if box else (0, 0, 0)
            if back:   # trộn mép với màu nền chỗ đặt icon
                col = tuple(round(col[i] + back[i] * (9 - box) / 9) for i in range(3))
            row.append("#%02x%02x%02x" % col)
            arow.append(box >= 5 or bool(back))
        rows.append("{" + " ".join(row) + "}")
        alpha.append(arow)
    img.put(" ".join(rows))
    if not back:
        for py, arow in enumerate(alpha):
            for px, a in enumerate(arow):
                if not a:
                    img.transparency_set(px, py, True)
    return img

def help_icon(parent, text):
    """Dấu ⓘ: rê chuột vào hiện giải thích (giống dấu ? cạnh tiêu đề của Google Trends)."""
    icon = ctk.CTkLabel(parent, text="ⓘ", font=(FONT, 12), text_color=MUTED, width=14, cursor="question_arrow")
    box = {}
    def show(e):
        t = box["t"] = tk.Toplevel(icon)
        t.wm_overrideredirect(True)
        t.attributes("-topmost", True)
        tk.Label(t, text=text, bg=SURF2, fg=TEXT, font=(FONT, 10), wraplength=300, justify="left", padx=10, pady=8,
                 highlightthickness=1, highlightbackground=LINE).pack()
        t.geometry(f"+{e.x_root + 12}+{e.y_root + 14}")
    def hide(_e):
        if "t" in box:
            box.pop("t").destroy()
    icon.bind("<Enter>", show)
    icon.bind("<Leave>", hide)
    return icon

class TabBar(ctk.CTkFrame):
    """Thanh tab gạch chân: chữ + vạch xanh trượt dưới tab đang chọn. API giống CTkSegmentedButton (set/get + command(nhãn))."""
    def __init__(self, parent, values, command=None, font_size=14):
        super().__init__(parent, fg_color="transparent")
        self.command, self.cur, self.btns = command, None, {}
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(fill="x")
        for v in values:
            b = ctk.CTkButton(row, text=v, fg_color="transparent", hover_color=HOVER, text_color=MUTED, height=34, width=10,
                              corner_radius=8, font=(FONT_SEMI, font_size), command=lambda v=v: self._click(v))
            b.pack(side="left", padx=(0, 6))
            b.bind("<Configure>", lambda e: self._snap(), add="+")   # nút có kích thước thật rồi mới đặt được vạch
            self.btns[v] = b
        tk.Misc.bind(self, "<Map>", lambda e: self._snap(), add="+")   # set() lúc đang ẩn: hiện lại thì đặt vạch đúng tab
        ctk.CTkFrame(self, fg_color=LINE, height=1, corner_radius=0).pack(fill="x", pady=(4, 0))
        self.bar = ctk.CTkFrame(self, fg_color=ACCENT, height=3, corner_radius=2)
        self._x = None

    def _geo(self, v):
        b = self.btns[v]
        return unscale(b, b.winfo_x()) + 8, max(unscale(b, b.winfo_width()) - 16, 12), unscale(b, b.winfo_y() + b.winfo_height()) + 2

    def _put(self, x, y, w):
        self.bar.configure(width=w)   # CustomTkinter: width chỉ đặt qua configure, không qua place
        self.bar.place(x=x, y=y)

    def _snap(self):
        if self.cur:
            x, w, y = self._geo(self.cur)
            self._put(x, y, w); self._x = (x, w)

    def _click(self, v):
        self.set(v)
        if self.command:
            self.command(v)

    def get(self):
        return self.cur

    def set(self, v):
        self.cur = v
        for k, b in self.btns.items():
            b.configure(text_color=TEXT if k == v else MUTED)
        if not self.winfo_ismapped():
            self._x = None   # chưa hiện: đặt vạch khi hiện lại (<Map>)
            return
        x, w, y = self._geo(v)
        if self._x is None:
            self._put(x, y, w); self._x = (x, w)
        else:
            (x0, w0), self._x = self._x, (x, w)
            ease(self.bar, 0, 1, 180, lambda t: self._put(x0 + (x - x0) * t, y, w0 + (w - w0) * t))
