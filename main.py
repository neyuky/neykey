"""NeyKey - entry point. Run: python main.py"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
if __name__ == "__main__":
    if "--background" in sys.argv:          # Task Scheduler gọi mỗi ngày: cập nhật không cần mở cửa sổ
        from app.background import main
        main()
    else:
        from app.ui.main_window import run
        run()
