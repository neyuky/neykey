"""Build NeyKey (PyInstaller onedir: mở nhanh, không phải giải nén mỗi lần). Run from anywhere: python scripts/build_exe.py [--distpath DIR] [--workpath DIR]
Needs: pip install pyinstaller. Data (data/neykey.db, config.local.json) is created next to the exe. No code-signing (expect SmartScreen warning)."""
import shutil, subprocess, sys, tempfile
from pathlib import Path

root = Path(__file__).resolve().parent.parent
args = sys.argv[1:]
dist = Path(args[args.index("--distpath") + 1]) if "--distpath" in args else root / "dist"
app_dir = dist / "NeyKey"
# PyInstaller --noconfirm xóa sạch dist/NeyKey trước khi build: cất dữ liệu người dùng ra ngoài rồi trả lại
keep = [p for p in (app_dir / "data", app_dir / "config.local.json") if p.exists()]
tmp = Path(tempfile.mkdtemp(prefix="neykey_keep_"))
for p in keep:
    shutil.move(str(p), tmp / p.name)
icon = root / "assets" / "neykey.ico"
cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--onedir", "--windowed", "--name", "NeyKey",
       "--collect-all", "customtkinter", "--icon", str(icon), "--add-data", f"{icon}:assets",
       "--add-data", f"{root / 'assets' / 'discover.png'}:assets",
       "--add-data", f"{root / 'assets' / 'discover-small.png'}:assets",
       "--specpath", str(root / "build"), *args, str(root / "main.py")]
code = subprocess.call(cmd, cwd=root)
app_dir.mkdir(parents=True, exist_ok=True)
for p in keep:
    shutil.move(str(tmp / p.name), app_dir / p.name)
if code == 0:
    shutil.copy2(root / "docs" / "HuongDan.html", app_dir / "HuongDan.html")   # hướng dẫn cài đặt đi kèm exe (nút trong Cài đặt mở file này)
    # zip để đăng GitHub Release: KHÔNG kèm data/ và config.local.json (dữ liệu + key + phiên đăng nhập của người build)
    import re, zipfile
    ver = re.search(r'APP_VERSION = "([^"]+)"', (root / "app" / "config.py").read_text(encoding="utf-8")).group(1)
    out = dist / f"NeyKey-{ver}.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in app_dir.rglob("*"):
            rel = f.relative_to(app_dir)
            if f.is_file() and rel.parts[0] not in ("data", "config.local.json"):
                z.write(f, Path("NeyKey") / rel)
    print("Release zip:", out)
sys.exit(code)
