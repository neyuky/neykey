"""Biểu đồ vẽ bằng tk.Canvas (không thêm thư viện): đường lên xuống của Trends và biểu đồ tròn (donut)."""
import tkinter as tk
from . import theme

def canvas(parent, h):
    return tk.Canvas(parent, height=h, bg=theme.SURF, highlightthickness=0)

def line(cv, points, empty_text, ymax=None, ymin=0):
    """points: [(ngày 'YYYY-MM-DD...', giá trị)]. Mặc định trục Y 0-100 (thang Google Trends); ymax=None -> 100, số khác -> trục theo số thật."""
    top = ymax or 100
    cv.delete("all")
    w, h = max(cv.winfo_width(), 300), (cv.winfo_height() if cv.winfo_height() > 1 else int(cv["height"]))   # canvas co giãn theo cửa sổ
    vals = [v for _d, v in points or []]
    if len(vals) < 2:
        cv.create_text(w / 2, h / 2, text=empty_text, fill=theme.MUTED, font=(theme.FONT, 10), width=w - 40)
        return
    l, r, t, b = 34, 10, 10, 24
    X = lambda i: l + (w - l - r) * i / (len(vals) - 1)
    Y = lambda v: t + (h - t - b) * (1 - (v - ymin) / ((top - ymin) or 1))
    for g in (ymin, (ymin + top) / 2, top):
        cv.create_line(l, Y(g), w - r, Y(g), fill=theme.LINE, dash=(2, 3) if g != ymin else ())
        cv.create_text(l - 6, Y(g), text=f"{g:,.0f}", anchor="e", fill=theme.MUTED, font=(theme.FONT, 8))
    xy = [c for i, v in enumerate(vals) for c in (X(i), Y(v))]
    cv.create_polygon(X(0), Y(ymin), *xy, X(len(vals) - 1), Y(ymin), fill=theme.FILL, outline="")   # vùng dưới đường
    cv.create_line(*xy, fill=theme.ACCENT, width=2)   # không làm cong: cong sẽ vượt số thật và lệch vùng tô
    cv.create_oval(xy[-2] - 4, xy[-1] - 4, xy[-2] + 4, xy[-1] + 4, fill=theme.ACCENT, outline=theme.SURF, width=2)
    fmt = lambda d: f"{d[8:10]}/{d[5:7]}" if len(d) >= 10 else d
    for i, anchor in ((0, "w"), (len(vals) // 2, "center"), (len(vals) - 1, "e")):
        cv.create_text(X(i), h - 8, text=fmt(str(points[i][0])), anchor=anchor, fill=theme.MUTED, font=(theme.FONT, 8))

def donut(cv, parts, center_text, empty_text):
    """parts: [(nhãn, số, màu)]. Bên trái là vòng tròn, bên phải chú thích."""
    cv.delete("all")
    w, h = max(cv.winfo_width(), 300), int(cv["height"])
    total = sum(n for _l, n, _c in parts)
    d, x0, y0 = h - 20, 12, 10
    if not total:
        cv.create_oval(x0, y0, x0 + d, y0 + d, outline=theme.LINE, width=14)
        cv.create_text(w / 2 + d / 2, h / 2, text=empty_text, fill=theme.MUTED, font=(theme.FONT, 10), width=w - d - 50)
        return
    start = 90.0
    for _l, n, c in parts:
        if n:
            ext = -360 * n / total
            if abs(ext) >= 359.99:   # 1 phần 100%: arc 360 độ không vẽ được, dùng hình tròn
                cv.create_oval(x0, y0, x0 + d, y0 + d, fill=c, outline=theme.SURF, width=2)
            else:
                cv.create_arc(x0, y0, x0 + d, y0 + d, start=start, extent=ext, fill=c, outline=theme.SURF, width=2, style=tk.PIESLICE)
            start += ext
    hole = d * 0.28
    cx, cy = x0 + d / 2, y0 + d / 2
    cv.create_oval(cx - hole, cy - hole, cx + hole, cy + hole, fill=theme.SURF, outline=theme.SURF)
    cv.create_text(cx, cy, text=center_text, fill=theme.TEXT, font=(theme.FONT, 15, "bold"))
    lx, ly = x0 + d + 18, y0 + 6
    done = sum(n for _l, n, c in parts if c != theme.PEND) or 1   # % tính trên từ đã chấm, từ chưa/đang phân tích chỉ hiện số
    for lab, n, c in parts:
        cv.create_rectangle(lx, ly + 3, lx + 10, ly + 13, fill=c, outline="")
        pct = "" if c == theme.PEND else f"  ·  {100 * n / done:.0f}%"
        cv.create_text(lx + 16, ly + 8, text=f"{lab}", anchor="w", fill=theme.TEXT, font=(theme.FONT, 10))
        cv.create_text(w - 10, ly + 8, text=f"{n}{pct}", anchor="e", fill=theme.MUTED, font=(theme.FONT, 10))
        ly += 24

def gauge(cv, value, text, label, color):
    """Đồng hồ nửa vòng kiểu vidIQ: nền xám, phần đã đạt theo màu mức điểm (quét dần từ 0), số to ở giữa."""
    w, h = int(cv["width"]), int(cv["height"])
    r = min(w / 2 - 12, h - 26)
    cx, cy = w / 2, h - 18
    box = (cx - r, cy - r, cx + r, cy + r)
    def draw(v):
        cv.delete("all")
        cv.create_arc(*box, start=0, extent=180, style=tk.ARC, outline=theme.LINE, width=12)
        if v is not None:
            cv.create_arc(*box, start=180, extent=-180 * max(0, min(v, 100)) / 100, style=tk.ARC, outline=color, width=12)
        cv.create_text(cx, cy - r * 0.32, text=text, fill=theme.TEXT, font=(theme.FONT_SEMI, 22))
        cv.create_text(cx, cy + 8, text=label, fill=color if value is not None else theme.MUTED, font=(theme.FONT_SEMI, 10))
    if value is None:
        cv._neykey_ease = getattr(cv, "_neykey_ease", 0) + 1   # huỷ hiệu ứng quét đang chạy của từ trước
        draw(None)
    else:
        theme.ease(cv, 0, value, 420, draw, frames=14)
