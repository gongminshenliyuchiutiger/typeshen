"""程式進入點：python -m typeshen"""
from __future__ import annotations

import ctypes
import logging
import sys
import threading
import tkinter as tk
from logging.handlers import RotatingFileHandler

from .config import APP_DIR, LOG_PATH

_MUTEX_NAME = "Local\\TypeShen_SingleInstance"


def _setup_logging() -> None:
    APP_DIR.mkdir(parents=True, exist_ok=True)
    handlers: list[logging.Handler] = [
        RotatingFileHandler(LOG_PATH, maxBytes=1_000_000, backupCount=2, encoding="utf-8")
    ]
    if sys.stderr:  # pythonw 執行時沒有 stderr
        handlers.append(logging.StreamHandler())
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=handlers,
    )
    threading.excepthook = lambda a: logging.error(
        "執行緒未處理的例外", exc_info=(a.exc_type, a.exc_value, a.exc_traceback)
    )


def _single_instance():
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    handle = kernel32.CreateMutexW(None, False, _MUTEX_NAME)
    if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
        return None
    return handle


def main() -> None:
    _setup_logging()
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)  # 高 DPI 螢幕下文字清晰
    except Exception:
        pass

    mutex = _single_instance()
    if mutex is None:
        ctypes.windll.user32.MessageBoxW(None, "TypeShen 已經在執行中（請看系統匣圖示）。", "TypeShen", 0x40)
        return

    from .app import App  # 延後匯入，讓上面的錯誤能先被記錄

    root = tk.Tk()
    root.withdraw()
    root.title("TypeShen")
    try:
        App(root)
        root.mainloop()
    except Exception:
        logging.exception("TypeShen 發生致命錯誤")
        raise
    finally:
        del mutex


if __name__ == "__main__":
    main()
