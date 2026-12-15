"""Chạy nền mỗi ngày (Task Scheduler gọi `NeyKey.exe --background`), kể cả khi người dùng không mở app:
cập nhật watchlist + số kênh của MỌI profile, rồi hiện 1 thông báo nhỏ góc phải dưới nếu có cảnh báo mới."""
import subprocess, sys, tempfile
from pathlib import Path
from .config import BASE_DIR
from .database import connect
from .i18n import _
from .models import profile as prm
from .utils.errors import NeyKeyError

TASK = "NeyKey Daily"

def run_all(con):
    """-> [(tên profile, câu cảnh báo)] mới sinh ra trong lần chạy này. Lỗi 1 profile (hết quota, mất mạng) không chặn profile khác."""
    from .tracking import tracker
    last = con.execute("SELECT COALESCE(MAX(id), 0) FROM alerts").fetchone()[0]
    for p in prm.list_all(con):
        try:
            tracker.update_watchlist(p.id, con)
        except NeyKeyError:
            pass   # lần sau thử lại; tác vụ nền không có ai để báo lỗi
    return [(r[0], r[1]) for r in con.execute(
        "SELECT p.name, a.message FROM alerts a JOIN profiles p ON p.id=a.profile_id WHERE a.id>? AND a.seen=0 ORDER BY a.id", (last,))]

def notify(items):
    """Thông báo nhỏ, tự tắt sau 20 giây; bấm 'Mở NeyKey' để xem."""
    import customtkinter as ctk
    from .ui import theme
    ctk.set_appearance_mode("dark")
    w = ctk.CTk(fg_color=theme.SURF)
    w.overrideredirect(True); w.attributes("-topmost", True)
    ctk.CTkLabel(w, text=_("NeyKey: {n} cảnh báo mới", n=len(items)), font=(theme.FONT, 14, "bold"), text_color=theme.TEXT).pack(anchor="w", padx=14, pady=(12, 4))
    for name, msg in items[:4]:
        ctk.CTkLabel(w, text=f"• {name}: {msg}", wraplength=360, justify="left", anchor="w", text_color=theme.MUTED, font=(theme.FONT, 12)).pack(anchor="w", padx=14)
    if len(items) > 4:
        ctk.CTkLabel(w, text=_("… và {n} cảnh báo khác", n=len(items) - 4), text_color=theme.MUTED, font=(theme.FONT, 12)).pack(anchor="w", padx=14)
    row = ctk.CTkFrame(w, fg_color="transparent"); row.pack(fill="x", padx=14, pady=12)
    ctk.CTkButton(row, text=_("Mở NeyKey"), width=120, command=lambda: (subprocess.Popen(launch_cmd()), w.destroy())).pack(side="left")
    ctk.CTkButton(row, text=_("Đóng"), width=80, fg_color=theme.SURF2, command=w.destroy).pack(side="left", padx=8)
    w.update_idletasks()
    w.geometry(f"+{w.winfo_screenwidth() - w.winfo_reqwidth() - 24}+{w.winfo_screenheight() - w.winfo_reqheight() - 72}")
    w.after(20000, w.destroy)
    w.mainloop()

def main():
    con = connect()
    try:
        items = run_all(con)
    finally:
        con.close()
    if items:
        notify(items)

def launch_cmd(*extra):
    if getattr(sys, "frozen", False):
        return [sys.executable, *extra]
    exe = Path(sys.executable)
    return [str(exe.with_name("pythonw.exe") if exe.with_name("pythonw.exe").exists() else exe), str(BASE_DIR / "main.py"), *extra]

def _xml(hour=9):
    cmd = launch_cmd("--background")
    args = " ".join(f'"{a}"' for a in cmd[1:])
    esc = lambda s: s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
    # StartWhenAvailable: máy tắt lúc 9h thì chạy ngay khi bật máy. Chỉ chạy khi đã đăng nhập Windows (cần để giải mã key + hiện thông báo).
    return f'''<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>NeyKey: cập nhật từ khóa đang theo dõi + số kênh mỗi ngày</Description></RegistrationInfo>
  <Triggers><CalendarTrigger><StartBoundary>2026-01-01T{hour:02d}:00:00</StartBoundary><ScheduleByDay><DaysInterval>1</DaysInterval></ScheduleByDay></CalendarTrigger></Triggers>
  <Principals><Principal id="Author"><LogonType>InteractiveToken</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal></Principals>
  <Settings><StartWhenAvailable>true</StartWhenAvailable><DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries><StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <RunOnlyIfNetworkAvailable>true</RunOnlyIfNetworkAvailable><ExecutionTimeLimit>PT1H</ExecutionTimeLimit><MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy></Settings>
  <Actions Context="Author"><Exec><Command>{esc(cmd[0])}</Command><Arguments>{esc(args)}</Arguments><WorkingDirectory>{esc(str(BASE_DIR))}</WorkingDirectory></Exec></Actions>
</Task>'''

def _schtasks(*args):
    r = subprocess.run(["schtasks", *args], capture_output=True, text=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return r.returncode, (r.stderr or r.stdout).strip()

def scheduled():
    return _schtasks("/Query", "/TN", TASK)[0] == 0

def schedule(on, hour=9):
    """Bật/tắt tác vụ Windows Task Scheduler (của tài khoản Windows hiện tại, không cần quyền admin)."""
    if not on:
        code, msg = _schtasks("/Delete", "/TN", TASK, "/F")
        if code and scheduled():
            raise NeyKeyError(_("Không tắt được chạy nền: {m}", m=msg))
        return
    f = Path(tempfile.gettempdir()) / "neykey_task.xml"
    f.write_text(_xml(hour), encoding="utf-16")
    try:
        code, msg = _schtasks("/Create", "/TN", TASK, "/XML", str(f), "/F")
    finally:
        f.unlink(missing_ok=True)
    if code:
        raise NeyKeyError(_("Không bật được chạy nền: {m}", m=msg))
