"""把文字輸入到目前游標所在的程式。"""
from __future__ import annotations

import logging
import time

import pyperclip
from pynput.keyboard import Controller, Key

log = logging.getLogger(__name__)
_kb = Controller()


def insert_text(text: str, method: str = "paste", restore_clipboard: bool = True) -> None:
    if not text:
        return
    if method == "type":
        _kb.type(text)
        return

    old = None
    if restore_clipboard:
        try:
            old = pyperclip.paste()
        except Exception:
            old = None

    pyperclip.copy(text)
    time.sleep(0.05)
    with _kb.pressed(Key.ctrl):
        _kb.press("v")
        _kb.release("v")

    if restore_clipboard and old:
        time.sleep(0.35)  # 等目標程式讀完剪貼簿
        try:
            if pyperclip.paste() == text:  # 使用者沒有另外複製東西才還原
                pyperclip.copy(old)
        except Exception:
            log.exception("還原剪貼簿失敗")
