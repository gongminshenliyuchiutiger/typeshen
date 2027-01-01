"""螢幕下方的浮動狀態列（錄音中／整理中／完成／錯誤）。

設計重點：
- 視窗永遠不搶焦點（WS_EX_NOACTIVATE）且滑鼠可穿透（WS_EX_TRANSPARENT），
  這樣文字才能貼回使用者原本的程式。
- 「隱藏」時不真的隱藏視窗，而是整個畫成透明色，避免 show/hide 造成焦點切換。
- 所有 Tk 操作都在主執行緒；其他執行緒透過 post() 丟進佇列。
"""
from __future__ import annotations

import ctypes
import math
import queue
import time
import tkinter as tk
import tkinter.font as tkfont
from collections import deque
from ctypes import wintypes
from typing import Callable

TRANSPARENT = "#010203"
BG = "#1c1c22"
FG = "#f2f2f7"
RED = "#ff453a"
BLUE = "#64d2ff"
GREEN = "#30d158"
ORANGE = "#ff9f0a"
GRAY = "#aeaeb2"

# 各狀態自動消失的秒數
_TIMEOUTS = {"done": 1.0, "info": 1.4, "error": 4.0}

_user32 = ctypes.windll.user32
GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000
HWND_TOPMOST = -1
SWP_NOMOVE, SWP_NOSIZE, SWP_NOACTIVATE = 0x2, 0x1, 0x10


def _work_area() -> tuple[int, int, int, int]:
    rect = wintypes.RECT()
    _user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0)  # SPI_GETWORKAREA
    return rect.left, rect.top, rect.right, rect.bottom


class Overlay:
    def __init__(self, root: tk.Tk, level_fn: Callable[[], float]):
        self.root = root
        self.level_fn = level_fn
        self.q: queue.Queue = queue.Queue()
        self.s = max(1.0, root.winfo_fpixels("1i") / 96.0)
        s = self.s
        self.W, self.H = int(360 * s), int(46 * s)

        w = self.win = tk.Toplevel(root)
        w.withdraw()
        w.overrideredirect(True)
        w.configure(bg=TRANSPARENT)
        w.attributes("-topmost", True)
        w.attributes("-transparentcolor", TRANSPARENT)
        w.attributes("-alpha", 0.94)
        self.c = tk.Canvas(w, width=self.W, height=self.H, bg=TRANSPARENT, highlightthickness=0, bd=0)
        self.c.pack()

        left, top, right, bottom = _work_area()
        x = left + (right - left - self.W) // 2
        y = bottom - self.H - int(28 * s)
        w.geometry(f"{self.W}x{self.H}+{x}+{y}")
        w.deiconify()
        w.update_idletasks()
        self.hwnd = _user32.GetParent(w.winfo_id())
        style = _user32.GetWindowLongW(self.hwnd, GWL_EXSTYLE)
        _user32.SetWindowLongW(
            self.hwnd, GWL_EXSTYLE,
            style | WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE,
        )

        self.font = tkfont.Font(family="Microsoft JhengHei UI", size=11, weight="bold")
        self.state = "hidden"
        self.msg = ""
        self.since = time.monotonic()
        self.levels: deque[float] = deque([0.0] * 20, maxlen=20)
        self._dirty = True
        self._tick()

    # ---- 執行緒安全的公開 API ----
    def post(self, state: str, msg: str = "") -> None:
        self.q.put((state, msg))

    # ---- 主執行緒 ----
    def _set(self, state: str, msg: str) -> None:
        self.state, self.msg, self.since = state, msg, time.monotonic()
        self._dirty = True
        if state == "recording":
            self.levels.extend([0.0] * self.levels.maxlen)
        if state != "hidden":
            _user32.SetWindowPos(self.hwnd, HWND_TOPMOST, 0, 0, 0, 0,
                                 SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)

    def _tick(self) -> None:
        try:
            while True:
                self._set(*self.q.get_nowait())
        except queue.Empty:
            pass
        now = time.monotonic()
        limit = _TIMEOUTS.get(self.state)
        if limit and now - self.since > limit:
            self._set("hidden", "")
        if self.state == "recording":
            lv = self.level_fn()
            self.levels.append(min(1.0, math.sqrt(lv / 0.12)) if lv > 0 else 0.0)
        if self.state in ("recording", "processing") or self._dirty:
            self._draw(now)
            self._dirty = False
        self.root.after(33, self._tick)

    def _pill(self, width: int) -> tuple[int, int, int, int]:
        c, H = self.c, self.H
        x0 = (self.W - width) // 2
        x1 = x0 + width
        r = H // 2
        c.create_oval(x0, 0, x0 + H, H, fill=BG, outline=BG)
        c.create_oval(x1 - H, 0, x1, H, fill=BG, outline=BG)
        c.create_rectangle(x0 + r, 0, x1 - r, H, fill=BG, outline=BG)
        return x0, 0, x1, H

    def _draw(self, now: float) -> None:
        c, s, H = self.c, self.s, self.H
        c.delete("all")
        cy = H // 2
        t = now - self.since

        if self.state == "hidden":
            return

        if self.state == "recording":
            x0, _, x1, _ = self._pill(int(230 * s))
            r = (5.5 + 1.5 * math.sin(t * 7)) * s
            dx = x0 + int(24 * s)
            c.create_oval(dx - r, cy - r, dx + r, cy + r, fill=RED, outline=RED)
            c.create_text(dx + int(16 * s), cy, text="聆聽中", anchor="w", fill=FG, font=self.font)
            bw, gap = max(2, int(3 * s)), max(1, int(2.5 * s))
            n = len(self.levels)
            bx = x1 - int(22 * s) - n * (bw + gap)
            maxh = H - int(18 * s)
            for i, v in enumerate(self.levels):
                h = max(int(3 * s), int(v * maxh))
                x = bx + i * (bw + gap)
                c.create_rectangle(x, cy - h // 2, x + bw, cy + h // 2, fill=FG, outline="")
            return

        if self.state == "processing":
            x0, _, _, _ = self._pill(int(150 * s))
            cx, rr = x0 + int(26 * s), int(8 * s)
            c.create_arc(cx - rr, cy - rr, cx + rr, cy + rr, start=-(t * 400) % 360, extent=270,
                         style="arc", outline=BLUE, width=max(2, int(2.5 * s)))
            c.create_text(cx + int(18 * s), cy, text="整理中…", anchor="w", fill=FG, font=self.font)
            return

        icon, color, text = {
            "done": ("✓", GREEN, self.msg or "已輸入"),
            "info": ("•", GRAY, self.msg),
            "error": ("⚠", ORANGE, self.msg),
        }.get(self.state, ("", FG, self.msg))
        label = f"{icon}  {text}"
        maxw = self.W - int(48 * s)
        while self.font.measure(label) > maxw and len(label) > 4:
            label = label[:-2] + "…"
        width = min(self.W, self.font.measure(label) + int(48 * s))
        self._pill(width)
        c.create_text(self.W // 2, cy, text=label, fill=color, font=self.font)
