"""全域快捷鍵監聽（pynput），支援「按住說話」與「切換」兩種模式。"""
from __future__ import annotations

import logging
from typing import Callable

from pynput import keyboard as kb

log = logging.getLogger(__name__)

LLKHF_INJECTED = 0x10

_ALIASES = {
    "right_ctrl": "ctrl_r", "rctrl": "ctrl_r", "right_control": "ctrl_r",
    "left_ctrl": "ctrl_l", "lctrl": "ctrl_l",
    "right_alt": "alt_r", "ralt": "alt_r",
    "right_shift": "shift_r", "rshift": "shift_r",
    "capslock": "caps_lock", "scrolllock": "scroll_lock",
    "right_win": "cmd_r", "win_r": "cmd_r",
}

_DISPLAY = {
    "ctrl_r": "右 Ctrl", "ctrl_l": "左 Ctrl", "alt_r": "右 Alt", "alt_l": "左 Alt",
    "shift_r": "右 Shift", "caps_lock": "Caps Lock", "scroll_lock": "Scroll Lock",
    "cmd_r": "右 Win", "pause": "Pause", "insert": "Insert", "menu": "選單鍵",
}


def normalize_name(name: str) -> str:
    n = name.strip().lower().replace(" ", "_")
    return _ALIASES.get(n, n)


def display_name(name: str) -> str:
    n = normalize_name(name)
    return _DISPLAY.get(n, n.upper())


def parse_key(name: str):
    n = normalize_name(name)
    if hasattr(kb.Key, n):
        return getattr(kb.Key, n)
    if len(n) == 1:
        return kb.KeyCode.from_char(n)
    raise ValueError(f"無法辨識的快捷鍵：{name}")


class HotkeyListener:
    def __init__(
        self,
        key_name: str,
        mode: str,
        on_start: Callable[[], None],
        on_stop: Callable[[], None],
        on_cancel: Callable[[bool], None],
        cancel_on_other_key: bool = True,
    ):
        self.key = parse_key(key_name)
        self.mode = mode
        self.on_start = on_start
        self.on_stop = on_stop
        self.on_cancel = on_cancel
        self.cancel_on_other_key = cancel_on_other_key
        self.recording = False
        self._pressed = False
        self._listener: kb.Listener | None = None

    def start(self) -> None:
        self._listener = kb.Listener(
            on_press=self._safe(self._on_press),
            on_release=self._safe(self._on_release),
            # 忽略程式自己送出的按鍵（例如 Ctrl+V），避免誤判
            win32_event_filter=lambda msg, data: not (data.flags & LLKHF_INJECTED),
        )
        self._listener.daemon = True
        self._listener.start()

    def stop(self) -> None:
        if self._listener:
            self._listener.stop()
            self._listener = None

    def set_mode(self, mode: str) -> None:
        if self.recording:
            self.recording = False
            self.on_cancel(True)
        self.mode = mode

    # pynput 的 callback 若拋例外會讓監聽器停止，所以包一層保護
    def _safe(self, fn):
        def wrapper(key):
            try:
                fn(key)
            except Exception:
                log.exception("快捷鍵處理錯誤")
        return wrapper

    def _match(self, key) -> bool:
        if key == self.key:
            return True
        if isinstance(self.key, kb.KeyCode) and isinstance(key, kb.KeyCode):
            if self.key.char and key.char:
                return key.char.lower() == self.key.char.lower()
        return False

    def _on_press(self, key) -> None:
        if self._match(key):
            if self._pressed:  # 長按的自動重複，忽略
                return
            self._pressed = True
            if self.mode == "hold":
                if not self.recording:
                    self.recording = True
                    self.on_start()
            else:
                self.recording = not self.recording
                (self.on_start if self.recording else self.on_stop)()
            return

        if not self.recording:
            return
        if key == kb.Key.esc:
            self.recording = False
            self.on_cancel(False)
        elif self.mode == "hold" and self._pressed and self.cancel_on_other_key:
            # 使用者其實是在按組合鍵（例如 右Ctrl+C），安靜地取消
            self.recording = False
            self.on_cancel(True)

    def _on_release(self, key) -> None:
        if not self._match(key):
            return
        self._pressed = False
        if self.mode == "hold" and self.recording:
            self.recording = False
            self.on_stop()
