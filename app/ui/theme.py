"""Bảng màu NeyKey, thành phần giao diện và icon chung cho chế độ sáng/tối."""
import struct
from pathlib import Path
import tkinter as tk
from tkinter import PhotoImage, ttk
import tkinter.font as tkfont
import customtkinter as ctk

PALETTES = {
    "dark": dict(BG="#0c0e18", SIDE="#111322", SURF="#161928", SURF2="#1e2235", LINE="#2b3047", HOVER="#292e48",
                 PRIMARY="#6945e6", PRIMARY_HOVER="#7956f5", ACCENT="#ae96ff", BLUE="#62b4ff", TEXT="#f5f5ff", MUTED="#b1b7cf", FAINT="#9099b9",
                 GOOD="#55e2b4", MID="#ffcb67", BAD="#ff899b", LOW="#949db8", PEND="#373d58",
                 GOOD_BG="#153b36", MID_BG="#3c321f", BAD_BG="#422532", FILL="#282354", ON_PRIMARY="#ffffff",
                 NODATA="#697594", SEL="#302759", ON_BADGE="#0b1220"),
    # Xám xanh dịu cho các vùng lớn, chữ xanh mực trên cả bảng và ô nhập.
    "light": dict(BG="#cbd3e0", SIDE="#d6ddea", SURF="#e0e5ef", SURF2="#d1d9e8", LINE="#b2bdd2", HOVER="#c2cce0",
                  PRIMARY="#543ab5", PRIMARY_HOVER="#462f9b", ACCENT="#4b319f", BLUE="#1c549e", TEXT="#19243a", MUTED="#3d4a63", FAINT="#495771",
                  GOOD="#065c48", MID="#764500", BAD="#a12843", LOW="#4e5b73", PEND="#b0bbd0",
                  GOOD_BG="#c1e1d7", MID_BG="#efdcbd", BAD_BG="#f0cfd5", FILL="#c7c9ea", ON_PRIMARY="#f2f3fc",
                  NODATA="#707c98", SEL="#c4c4ea", ON_BADGE="#f2f3fc"),
}
MODE = "dark"
FONT = "Segoe UI"
FONT_SEMI = "Segoe UI Semibold"
MONO = "Consolas"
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

def autowrap(label, pad=12, cap=1000, minimum=200):
    """Chữ dài xuống dòng theo bề rộng thật (label phải pack fill="x"); cap: dòng quá dài khó đọc nên tối đa ~1000."""
    def fit(e):
        w = int(min(cap, max(minimum, unscale(label, e.width) - pad)))
        if label.cget("wraplength") != w:
            label.configure(wraplength=w)
    tk.Misc.bind(label, "<Configure>", fit, add="+")   # khung ngoài; CTkLabel.bind gắn vào chữ bên trong -> tự co mãi (treo app)
    return label

def card(parent, **kw):
    return ctk.CTkFrame(parent, fg_color=SURF, corner_radius=14, border_width=1, border_color=LINE, **kw)

def h2(parent, text):
    return ctk.CTkLabel(parent, text=text, font=(FONT_SEMI, 16), text_color=TEXT, anchor="w")

def btn(parent, text, command, kind="primary", **kw):
    """kind: primary (tím) | ghost (nền nhạt) | quiet (chỉ chữ)."""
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
    t["CTkEntry"].update(fg_color=both(SURF2), border_color=both(LINE), border_width=1, text_color=both(TEXT), placeholder_text_color=both(FAINT), corner_radius=10)
    t["CTkOptionMenu"].update(fg_color=both(SURF2), button_color=both(SURF2), button_hover_color=both(HOVER), text_color=both(TEXT), corner_radius=10)
    t["CTkComboBox"].update(fg_color=both(SURF2), border_color=both(LINE), button_color=both(LINE), button_hover_color=both(HOVER), text_color=both(TEXT))
    t["CTkSegmentedButton"].update(fg_color=both(SURF2), selected_color=both(PRIMARY if MODE == "dark" else "#aeafe6"),
                                   selected_hover_color=both(PRIMARY_HOVER if MODE == "dark" else "#b5b7eb"),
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
    """Bảng ttk (không theo theme của CustomTkinter) -> nền theo bảng màu, dòng cao, chọn = tím chủ đạo."""
    ctk_defaults()
    st = ttk.Style(root)
    st.theme_use("clam")
    st.configure("Treeview", background=SURF, fieldbackground=SURF, foreground=TEXT, rowheight=34, borderwidth=0, font=(FONT, 10),
                 bordercolor=SURF, lightcolor=SURF, darkcolor=SURF)
    st.map("Treeview", background=[("selected", SEL)], foreground=[("selected", TEXT)])
    st.configure("Treeview.Heading", background=SURF2, foreground=MUTED, relief="flat", borderwidth=0, padding=(6, 6), font=(FONT, 10, "bold"))
    st.map("Treeview.Heading", background=[("active", LINE)])
    for o in ("Horizontal.TScrollbar", "Vertical.TScrollbar"):
        st.configure(o, background=LINE, troughcolor=SURF, bordercolor=SURF, arrowcolor=MUTED, lightcolor=LINE, darkcolor=LINE)
        st.map(o, background=[("active", PRIMARY)])

def logo(size, bg=None):
    """Dùng các ảnh PNG trong icon Windows cho cả sidebar và màn hình chào."""
    icon = (Path(__file__).resolve().parents[2] / "assets" / "neykey.ico").read_bytes()
    count = struct.unpack_from("<H", icon, 4)[0]
    frames = {}
    for index in range(count):
        width, length, offset = struct.unpack_from("<B7xII", icon, 6 + index * 16)
        frames[width or 256] = icon[offset:offset + length]  # ICO quy ước 0 là 256 px.

    width = min((w for w in frames if w >= size), default=max(frames))
    image = PhotoImage(data=frames[width], format="png")
    if width != size:
        # Tk chỉ zoom theo hệ số nguyên. Sao chép từng cột và hàng cho cỡ ngoài bộ icon.
        columns = PhotoImage(width=size, height=width)
        scaled = PhotoImage(width=size, height=size)
        for dest in range(size):
            src = int((dest + 0.5) * width / size)
            columns.tk.call(columns, "copy", image, "-from", src, 0, src + 1, width, "-to", dest, 0)
        for dest in range(size):
            src = int((dest + 0.5) * width / size)
            scaled.tk.call(scaled, "copy", columns, "-from", 0, src, size, src + 1, "-to", 0, dest)
        image = scaled
    if not bg:
        return image
    result = PhotoImage(width=size, height=size)
    result.put(bg, to=(0, 0, size, size))
    result.tk.call(result, "copy", image)
    return result

def discover_art(parent, background, *, small=False):
    """Ảnh xuất sẵn từ assets/discover.svg, không kéo giãn theo chiều rộng cửa sổ."""
    name = "discover-small.png" if small else "discover.png"
    image = PhotoImage(master=parent, file=str(Path(__file__).resolve().parents[2] / "assets" / name))
    label = tk.Label(parent, image=image, bg=background, bd=0, padx=0, pady=0)
    label.image = image
    return label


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
    """Thanh tab gạch chân: chữ + vạch tím trượt dưới tab đang chọn. API giống CTkSegmentedButton (set/get + command(nhãn))."""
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
