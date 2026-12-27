"""Biểu đồ vẽ bằng tk.Canvas (không thêm thư viện): đường lên xuống của Trends và biểu đồ tròn (donut)."""
import tkinter as tk
from . import theme

def _mix(left, right, fraction):
    rgb = []
    for i in (1, 3, 5):
        a, b = int(left[i:i + 2], 16), int(right[i:i + 2], 16)
        rgb.append(round(a + (b - a) * fraction))
    return "#%02x%02x%02x" % tuple(rgb)


def _stroke(cv, xy, width):
    """Chuyển tím sang xanh theo trục thời gian, tối đa 24 nét."""
    count = len(xy) // 2 - 1
    stride = max(1, (count + 23) // 24)
    for i in range(0, count, stride):
        color = _mix(theme.ACCENT, theme.BLUE, i / max(1, count - 1))
        cv.create_line(*xy[2*i:2*(i + stride + 1)], fill=color, width=width, capstyle=tk.ROUND)


def sparkline(parent, points, background, width=148, height=36):
    """Mức quan tâm 30 ngày trên cùng thang 0–100, không nội suy ngày bị thiếu."""
    cv = tk.Canvas(parent, width=width, height=height, bg=background, highlightthickness=0)
    if not points or len(points) < 2:
        cv.create_text(width/2, height/2, text="–", fill=theme.MUTED)
        return cv
    values = [value for day, value in points[-30:]]
    xy = []
    for index, value in enumerate(values):
        xy.extend((4 + (width - 8) * index / (len(values) - 1), height - 4 - value * (height - 8) / 100))
    cv.create_polygon(4, height - 2, *xy, width - 4, height - 2, fill=theme.FILL, outline="")
    _stroke(cv, xy, 2)
    cv.create_oval(width - 7, xy[-1] - 3, width - 1, xy[-1] + 3, fill=theme.BLUE, outline="")
    return cv


def canvas(parent, h):
    return tk.Canvas(parent, height=h, bg=theme.SURF, highlightthickness=0)

def _inspect(event):
    """Đọc đúng điểm mẫu gần con trỏ nhất, không nội suy."""
    cv = event.widget
    if not cv.series:
        return
    xy, points, top, bottom = cv.series
    start, end = xy[0], xy[-2]
    i = round((event.x - start) / (end - start) * (len(points) - 1))
    i = min(len(points) - 1, max(0, i))
    if cv.cursor_index == i:
        return
    cv.cursor_index = i
    cv.delete("probe")
    x, y = xy[2*i:2*i + 2]
    day, value = points[i]
    cv.create_line(x, top, x, bottom, fill=theme.MUTED, dash=(3, 3), tags="probe")
    cv.create_oval(x-5, y-5, x+5, y+5, fill=theme.BLUE, outline=theme.SURF, width=2, tags="probe")
    right = x < (start + end) / 2
    tx = x + (13 if right else -13)
    label = cv.create_text(tx, top + 10, text=f"{day}   {value:,}", anchor="w" if right else "e",
                           font=(theme.MONO, -13, "bold"), fill=theme.ON_PRIMARY, tags="probe")
    x0, y0, x1, y1 = cv.bbox(label)
    bg = cv.create_rectangle(x0-5, y0-3, x1+5, y1+3, fill=theme.PRIMARY, outline="", tags="probe")
    cv.tag_lower(bg, label)


def _clear_probe(event):
    event.widget.delete("probe")
    event.widget.cursor_index = None


def line(cv, points, empty_text, ymax=None, ymin=0):
    """points: [(ngày 'YYYY-MM-DD...', giá trị)]. Mặc định trục Y 0-100 (thang Google Trends); ymax=None -> 100, số khác -> trục theo số thật."""
    top = ymax or 100
    if not hasattr(cv, "series"):
        cv.bind("<Motion>", _inspect, add="+")
        cv.bind("<Leave>", _clear_probe, add="+")
    cv.series = cv.cursor_index = None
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
    cv.series = (xy, points, t, h - b)
    cv.create_polygon(X(0), Y(ymin), *xy, X(len(vals) - 1), Y(ymin), fill=theme.FILL, outline="")   # vùng dưới đường
    _stroke(cv, xy, 2)   # không làm cong: cong sẽ vượt số thật và lệch vùng tô
    cv.create_oval(xy[-2] - 4, xy[-1] - 4, xy[-2] + 4, xy[-1] + 4, fill=theme.BLUE, outline=theme.SURF, width=2)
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
    """20 vạch xiên, mỗi vạch tương ứng 5 điểm. Số bên trên là điểm chính xác."""
    w, h = int(cv["width"]), int(cv["height"])
    cv.delete("all")
    cv.create_text(w/2, h*.26, text=text, fill=theme.TEXT, font=(theme.MONO, -40, "bold"))
    pitch = (w - 18) / 20
    for i in range(20):
        x = 6 + i * pitch
        fill = theme.LINE
        if value is not None and i < round(value / 5):
            fill = _mix(theme.ACCENT, theme.BLUE, i / 19)
        cv.create_polygon(x, h*.65, x+5, h*.5, x+pitch+3, h*.5, x+pitch-2, h*.65, fill=fill, outline="")
    cv.create_text(w/2, h*.83, text=label, fill=color if color != theme.NODATA else theme.MUTED,
                   font=(theme.FONT_SEMI, -12))
