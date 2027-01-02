"""系統匣圖示與選單（pystray）。選單動作在 pystray 執行緒中觸發。"""
from __future__ import annotations

from typing import TYPE_CHECKING

import pystray
from PIL import Image, ImageDraw

from .config import find_asset
from .hotkey import display_name, normalize_name

_HOTKEY_PRESETS = [
    ("ctrl_r", "右 Ctrl（預設）"),
    ("alt_r", "右 Alt"),
    ("shift_r", "右 Shift"),
    ("f8", "F8"),
    ("f9", "F9（筆電推薦）"),
    ("f10", "F10"),
    ("caps_lock", "Caps Lock"),
    ("insert", "Insert"),
]

if TYPE_CHECKING:
    from .app import App


def make_icon(bg: str) -> Image.Image:
    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((0, 0, size - 1, size - 1), fill=bg)
    # 麥克風
    d.rounded_rectangle((24, 12, 40, 38), radius=8, fill="white")
    d.arc((17, 20, 47, 46), start=0, end=180, fill="white", width=4)
    d.line((32, 46, 32, 53), fill="white", width=4)
    d.line((24, 53, 40, 53), fill="white", width=4)
    return img


def _load_icon(filename: str, fallback_bg: str) -> Image.Image:
    p = find_asset(filename)
    if p is not None:
        try:
            return Image.open(p).convert("RGBA").resize((64, 64), Image.Resampling.LANCZOS)
        except Exception:
            pass
    return make_icon(fallback_bg)


ICON_IDLE = _load_icon("typeshen_idle.png", "#5e5ce6")
ICON_REC = _load_icon("typeshen_rec.png", "#ff453a")


class Tray:
    def __init__(self, app: "App"):
        self.app = app
        M = pystray.MenuItem
        cfg = lambda: app.cfg  # noqa: E731 每次都讀最新設定（重新載入後仍正確）
        menu = pystray.Menu(
            M(lambda item: f"快捷鍵：{display_name(cfg()['hotkey'])}", None, enabled=False),
            M(
                "切換快捷鍵",
                pystray.Menu(
                    *[
                        M(
                            label,
                            (lambda k: lambda: app.set_hotkey(k))(key),
                            checked=(lambda k: lambda item: normalize_name(cfg()["hotkey"]) == k)(key),
                            radio=True,
                        )
                        for key, label in _HOTKEY_PRESETS
                    ]
                ),
            ),
            pystray.Menu.SEPARATOR,
            M("自動（有金鑰用雲端，沒有就離線）", lambda: app.set_engine("auto"),
              checked=lambda item: cfg()["engine"] == "auto", radio=True),
            M("離線辨識（免金鑰、不連網）", lambda: app.set_engine("local"),
              checked=lambda item: cfg()["engine"] == "local", radio=True),
            M("Groq 雲端（更準＋可 AI 潤飾）", lambda: app.set_engine("groq"),
              checked=lambda item: cfg()["engine"] == "groq", radio=True),
            pystray.Menu.SEPARATOR,
            M("按住說話（放開送出）", lambda: app.set_mode("hold"),
              checked=lambda item: cfg()["mode"] == "hold", radio=True),
            M("切換模式（按一下開始／結束）", lambda: app.set_mode("toggle"),
              checked=lambda item: cfg()["mode"] == "toggle", radio=True),
            pystray.Menu.SEPARATOR,
            M("AI 潤飾（使用 Groq 時）", lambda: app.toggle("refine_enabled"),
              checked=lambda item: cfg()["refine_enabled"]),
            M("提示音", lambda: app.toggle("sounds"),
              checked=lambda item: cfg()["sounds"]),
            pystray.Menu.SEPARATOR,
            M(lambda item: "更改 Groq API 金鑰…" if app.cfg.api_key else "設定 Groq API 金鑰（選用）…",
              lambda: app.call_in_main(app.ask_api_key)),
            M("開啟設定檔", app.open_config),
            M("重新載入設定", lambda: app.call_in_main(app.reload_config)),
            M("開啟歷史紀錄", app.open_history),
            M("開啟記錄檔", app.open_log),
            M("FB 粉絲專頁：快樂鯉魚秋老虎", app.open_fb),
            M("關於 TypeShen…", lambda: app.call_in_main(app.show_about)),
            pystray.Menu.SEPARATOR,
            M("結束 TypeShen", lambda: app.call_in_main(app.quit)),
        )
        self.icon = pystray.Icon("TypeShen", ICON_IDLE, "TypeShen 語音輸入", menu)

    def run(self) -> None:
        self.icon.run_detached()

    def set_recording(self, on: bool) -> None:
        try:
            self.icon.icon = ICON_REC if on else ICON_IDLE
        except Exception:
            pass

    def refresh(self) -> None:
        try:
            self.icon.update_menu()
        except Exception:
            pass

    def stop(self) -> None:
        try:
            self.icon.stop()
        except Exception:
            pass
