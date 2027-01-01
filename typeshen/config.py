"""設定檔管理。

綠色版（打包成 exe）：資料存在 exe 旁邊的 TypeShen_data\\ 資料夾，不寫入系統。
若 exe 所在資料夾無法寫入（例如放在 Program Files），改存到 %APPDATA%\\TypeShen。
原始碼執行：存在 %APPDATA%\\TypeShen。
"""
from __future__ import annotations

import copy
import json
import logging
import os
import sys
from pathlib import Path

APP_NAME = "TypeShen"
FB_NAME = "快樂鯉魚秋老虎"
FB_URL = "https://www.facebook.com/happyliyuchilltiger/"
COPYRIGHT_TEXT = "Copyright © Liyuchiutiger Gongminshen"
FROZEN = getattr(sys, "frozen", False)
# exe 所在資料夾（打包後）或專案根目錄（原始碼）
APP_BASE = Path(sys.executable).resolve().parent if FROZEN else Path(__file__).resolve().parent.parent


def find_asset(name: str) -> Path | None:
    """依序尋找資源檔：exe 旁邊 assets/ → exe 內嵌 assets/ → 專案目錄 assets/。"""
    candidates = [APP_BASE / "assets" / name]
    if hasattr(sys, "_MEIPASS"):
        candidates.append(Path(sys._MEIPASS) / "assets" / name)
    candidates.append(Path(__file__).resolve().parent.parent / "assets" / name)
    for p in candidates:
        if p.exists():
            return p
    return None


def _pick_data_dir() -> Path:
    appdata = Path(os.environ.get("APPDATA", str(Path.home()))) / APP_NAME
    if not FROZEN:
        return appdata
    portable = APP_BASE / "TypeShen_data"
    try:
        portable.mkdir(parents=True, exist_ok=True)
        probe = portable / ".write_test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return portable
    except OSError:
        return appdata


APP_DIR = _pick_data_dir()
CONFIG_PATH = APP_DIR / "config.json"
HISTORY_PATH = APP_DIR / "history.jsonl"
LOG_PATH = APP_DIR / "typeshen.log"

log = logging.getLogger(__name__)

DEFAULTS: dict = {
    # 辨識引擎：auto = 有 Groq 金鑰用雲端、沒有就用離線；local = 固定離線；groq = 固定雲端
    "engine": "auto",
    # Groq API 金鑰（選用，也可用環境變數 GROQ_API_KEY）
    "groq_api_key": "",
    # 快捷鍵：ctrl_r（右 Ctrl）、f9、caps_lock、scroll_lock、pause、insert …
    "hotkey": "ctrl_r",
    # hold = 按住說話、放開送出；toggle = 按一下開始、再按一下結束
    "mode": "hold",
    # 按住模式下，若同時按了其他鍵（例如 右Ctrl+C），視為一般快捷鍵並取消錄音
    "cancel_on_other_key": True,
    # 語音辨識（離線 SenseVoice 語言：auto / zh / en / ja / ko / yue）
    "language": "zh",
    "local_language": "auto",
    "stt_model": "whisper-large-v3-turbo",
    "stt_prompt": "以下是一段台灣人說的話，使用繁體中文與全形標點符號，可能夾雜英文單字。",
    # AI 潤飾（需要 Groq 金鑰）
    "refine_enabled": True,
    "refine_model": "llama-3.3-70b-versatile",
    "refine_prompt_extra": "",
    # 自訂詞彙（人名、專有名詞），會同時提示辨識與潤飾
    "dictionary": [],
    # 最後再用 OpenCC 轉成台灣繁體，確保不會出現簡體字
    "to_traditional": True,
    # 輸入方式：paste = 剪貼簿貼上（快）；type = 模擬逐字打字（不動剪貼簿，較慢）
    "insert_method": "paste",
    "restore_clipboard": True,
    # 錄音
    "sample_rate": 16000,
    "input_device": None,
    "keep_mic_open": False,
    "min_duration": 0.4,
    "silence_threshold": 0.006,
    # 其他
    "sounds": True,
    "save_history": True,
}


class Config(dict):
    @classmethod
    def load(cls) -> "Config":
        APP_DIR.mkdir(parents=True, exist_ok=True)
        data = copy.deepcopy(DEFAULTS)
        user: dict = {}
        if CONFIG_PATH.exists():
            try:
                user = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
                data.update(user)
            except Exception:
                log.exception("讀取設定檔失敗，改用預設值")
        cfg = cls(data)
        # 補上新版本新增的欄位
        if not CONFIG_PATH.exists() or set(DEFAULTS) - set(user):
            cfg.save()
        return cfg

    def save(self) -> None:
        APP_DIR.mkdir(parents=True, exist_ok=True)
        CONFIG_PATH.write_text(
            json.dumps(dict(self), ensure_ascii=False, indent=2), encoding="utf-8"
        )

    @property
    def api_key(self) -> str:
        return (self.get("groq_api_key") or os.environ.get("GROQ_API_KEY", "")).strip()

    @property
    def use_groq(self) -> bool:
        """這次辨識是否走 Groq 雲端。"""
        engine = self.get("engine", "auto")
        if engine == "groq":
            return True
        if engine == "local":
            return False
        return bool(self.api_key)
