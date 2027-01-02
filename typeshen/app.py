"""主控制器：串起 快捷鍵 → 錄音 → 辨識 → 潤飾 → 貼上。

執行緒模型：
- 主執行緒：Tk（浮動視窗、對話框）
- pynput 執行緒：快捷鍵事件（不可阻塞，只做派工）
- ctrl 執行緒：依序開關麥克風
- worker 執行緒：依序處理每段錄音（呼叫 API、貼上文字）
- pystray 執行緒：系統匣選單
"""
from __future__ import annotations

import json
import logging
import os
import queue
import threading
import time
import tkinter as tk
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from . import dialogs, sounds
from .config import APP_DIR, CONFIG_PATH, FB_URL, HISTORY_PATH, LOG_PATH, Config
from .groq_api import ApiError, refine, transcribe, verify_key
from .hotkey import HotkeyListener, display_name
from .inserter import insert_text
from .local_asr import LocalEngine
from .overlay import Overlay
from .recorder import Recorder, has_speech, to_wav_bytes
from .tray import Tray

log = logging.getLogger(__name__)


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.cfg = Config.load()
        self._main_q: queue.Queue = queue.Queue()
        self._jobs: queue.Queue = queue.Queue()
        self._ctrl = ThreadPoolExecutor(max_workers=1, thread_name_prefix="mic")
        self._opencc = None
        self._dialog_open = False
        self.is_recording = False

        self.recorder = self._make_recorder()
        self.local = LocalEngine(self.cfg["local_language"])
        self._local_started = False
        if self.cfg["engine"] != "groq":
            self._ensure_local()
        self.overlay = Overlay(root, lambda: self.recorder.level)
        self.hotkeys = self._make_hotkeys()
        self.hotkeys.start()
        threading.Thread(target=self._worker, name="worker", daemon=True).start()

        self.tray = Tray(self)
        self.tray.run()
        self.root.after(50, self._pump)

        key = display_name(self.cfg["hotkey"])
        if self.cfg.use_groq:
            self.overlay.post("info", f"TypeShen 已啟動（Groq 雲端）：按住「{key}」說話")
        elif self.local.available:
            self.overlay.post("info", f"TypeShen 已啟動（離線模式）：按住「{key}」說話")
        else:
            self.overlay.post("error", "找不到離線模型，請從系統匣設定 Groq API 金鑰")
        log.info("TypeShen 啟動，資料夾=%s 引擎=%s 快捷鍵=%s 模式=%s",
                 APP_DIR, self.cfg["engine"], self.cfg["hotkey"], self.cfg["mode"])

    def _ensure_local(self) -> None:
        if not self._local_started and self.local.available:
            self._local_started = True
            self.local.load_async()

    # ------------------------------------------------------------ 建構
    def _make_recorder(self) -> Recorder:
        rec = Recorder(self.cfg["sample_rate"], self.cfg["input_device"], self.cfg["keep_mic_open"])
        if rec.keep_open:
            self._ctrl.submit(self._guard(rec.warmup))
        return rec

    def _make_hotkeys(self) -> HotkeyListener:
        return HotkeyListener(
            self.cfg["hotkey"], self.cfg["mode"],
            on_start=self._on_start, on_stop=self._on_stop, on_cancel=self._on_cancel,
            cancel_on_other_key=self.cfg["cancel_on_other_key"],
        )

    def _guard(self, fn):
        def run():
            try:
                fn()
            except Exception as e:
                log.exception("麥克風操作失敗")
                self.overlay.post("error", f"麥克風錯誤：{e.__class__.__name__}")
        return run

    # ------------------------------------------------------------ 主執行緒派工
    def call_in_main(self, fn) -> None:
        self._main_q.put(fn)

    def _pump(self) -> None:
        try:
            while True:
                self._main_q.get_nowait()()
        except queue.Empty:
            pass
        except Exception:
            log.exception("主執行緒工作失敗")
        self.root.after(50, self._pump)

    # ------------------------------------------------------------ 快捷鍵事件（pynput 執行緒）
    def _on_start(self) -> None:
        self.is_recording = True
        self.overlay.post("recording")
        self.tray.set_recording(True)
        if self.cfg["sounds"]:
            sounds.play("start")
        self._ctrl.submit(self._guard(self.recorder.start))

    def _on_stop(self) -> None:
        self.is_recording = False
        self.tray.set_recording(False)
        self._ctrl.submit(self._guard(self._finish_recording))

    def _on_cancel(self, silent: bool) -> None:
        self.is_recording = False
        self.tray.set_recording(False)
        self._ctrl.submit(self._guard(self.recorder.stop))
        self.overlay.post("hidden" if silent else "info", "" if silent else "已取消")

    def _finish_recording(self) -> None:  # ctrl 執行緒
        samples = self.recorder.stop()
        sr = self.recorder.sample_rate
        duration = len(samples) / sr if sr else 0
        if duration < self.cfg["min_duration"]:
            self.overlay.post("hidden")
            return
        if not has_speech(samples, sr, self.cfg["silence_threshold"]):
            self.overlay.post("info", "沒有偵測到說話聲")
            return
        if self.cfg["sounds"]:
            sounds.play("stop")
        self.overlay.post("processing")
        self._jobs.put((samples, sr, duration))

    # ------------------------------------------------------------ 處理錄音（worker 執行緒）
    def _worker(self) -> None:
        while True:
            job = self._jobs.get()
            if job is None:
                return
            try:
                self._process(*job)
            except Exception as e:
                log.exception("處理錄音失敗")
                self._result("error", f"發生錯誤：{e.__class__.__name__}")

    def _result(self, state: str, msg: str = "") -> None:
        if state == "error" and self.cfg["sounds"]:
            sounds.play("error")
        if not self.is_recording:  # 使用者已經開始下一段錄音，就不要蓋掉錄音畫面
            self.overlay.post(state, msg)

    def _transcribe(self, samples, sr: int) -> tuple[str, str, bool]:
        """回傳（逐字稿, 提示訊息, 是否走 Groq）。"""
        cfg = self.cfg
        if cfg.use_groq:
            try:
                raw = transcribe(
                    to_wav_bytes(samples, sr), cfg.api_key, cfg["stt_model"], cfg["language"],
                    cfg["stt_prompt"], cfg["dictionary"],
                )
                return raw, "", True
            except ApiError as e:
                if cfg["engine"] != "auto" or not self.local.available:
                    raise
                log.warning("Groq 失敗（%s），改用離線辨識", e)
                self._ensure_local()
                return self.local.transcribe(samples, sr), f"{e}，已改用離線辨識", False
        self._ensure_local()
        return self.local.transcribe(samples, sr), "", False

    def _process(self, samples, sr: int, duration: float) -> None:
        cfg = self.cfg
        t0 = time.perf_counter()
        try:
            raw, note, via_groq = self._transcribe(samples, sr)
        except (ApiError, RuntimeError) as e:
            self._result("error", str(e))
            return
        t1 = time.perf_counter()
        if not raw:
            self._result("info", "沒有辨識到內容")
            return

        text = raw
        if via_groq and cfg["refine_enabled"]:
            try:
                text = refine(raw, cfg.api_key, cfg["refine_model"], cfg["refine_prompt_extra"], cfg["dictionary"])
            except ApiError as e:
                log.warning("潤飾失敗：%s", e)
                note = "潤飾失敗，已輸入原文"
        t2 = time.perf_counter()
        if cfg["to_traditional"]:
            text = self._to_traditional(text)

        insert_text(text, cfg["insert_method"], cfg["restore_clipboard"])
        log.info("錄音 %.1fs｜%s 辨識 %.2fs｜潤飾 %.2fs｜%s", duration,
                 "Groq" if via_groq else "離線", t1 - t0, t2 - t1, text)
        self._result("info" if note else "done", note)
        if cfg["save_history"]:
            self._save_history(raw, text, duration)

    def _to_traditional(self, text: str) -> str:
        try:
            if self._opencc is None:
                from opencc import OpenCC
                self._opencc = OpenCC("s2twp")
            return self._opencc.convert(text)
        except Exception:
            log.exception("OpenCC 轉換失敗")
            return text

    def _save_history(self, raw: str, text: str, duration: float) -> None:
        try:
            with HISTORY_PATH.open("a", encoding="utf-8") as f:
                f.write(json.dumps({
                    "time": datetime.now().isoformat(timespec="seconds"),
                    "duration": round(duration, 2), "raw": raw, "text": text,
                }, ensure_ascii=False) + "\n")
        except Exception:
            log.exception("寫入歷史紀錄失敗")

    # ------------------------------------------------------------ 選單動作
    def set_mode(self, mode: str) -> None:
        self.cfg["mode"] = mode
        self.cfg.save()
        self.hotkeys.set_mode(mode)
        self.tray.refresh()

    def set_hotkey(self, key_name: str) -> None:
        old_key = self.cfg["hotkey"]
        if old_key == key_name:
            return
        self.cfg["hotkey"] = key_name
        self.hotkeys.stop()
        try:
            self.hotkeys = self._make_hotkeys()
        except ValueError as e:
            self.cfg["hotkey"] = old_key
            self.hotkeys = self._make_hotkeys()
            self.hotkeys.start()
            self.overlay.post("error", str(e))
            return
        self.hotkeys.start()
        self.cfg.save()
        self.tray.refresh()
        self.overlay.post("done", f"快捷鍵已切換為：{display_name(key_name)}")
        log.info("快捷鍵已切換為：%s", key_name)

    def set_engine(self, engine: str) -> None:
        if engine == "groq" and not self.cfg.api_key:
            self.overlay.post("error", "請先設定 Groq API 金鑰")
            self.call_in_main(self.ask_api_key)
        if engine == "local" and not self.local.available:
            self.overlay.post("error", "找不到離線模型")
            return
        self.cfg["engine"] = engine
        self.cfg.save()
        if engine != "groq":
            self._ensure_local()
        self.tray.refresh()

    def toggle(self, key: str) -> None:
        self.cfg[key] = not self.cfg[key]
        self.cfg.save()
        self.tray.refresh()

    def ask_api_key(self) -> None:  # 主執行緒
        if self._dialog_open:
            return
        self._dialog_open = True
        try:
            key = dialogs.ask_api_key(self.root, self.cfg.get("groq_api_key", ""))
        finally:
            self._dialog_open = False
        if key is None:  # 按了取消
            return
        self.cfg["groq_api_key"] = key
        if not key and self.cfg["engine"] == "groq":
            self.cfg["engine"] = "auto"
        self.cfg.save()
        self.tray.refresh()
        if not key:
            self._ensure_local()
            self.overlay.post("info", "已清除金鑰，改用離線辨識")
            return

        def check():
            try:
                verify_key(key)
                self.overlay.post("done", f"金鑰有效！按住「{display_name(self.cfg['hotkey'])}」開始說話")
            except ApiError as e:
                self.overlay.post("error", str(e))
        threading.Thread(target=check, daemon=True).start()

    def reload_config(self) -> None:
        old = self.cfg
        self.cfg = Config.load()
        self.hotkeys.stop()
        try:
            self.hotkeys = self._make_hotkeys()
        except ValueError as e:
            self.overlay.post("error", str(e))
            self.cfg["hotkey"] = old["hotkey"]
            self.hotkeys = self._make_hotkeys()
        self.hotkeys.start()
        self._ctrl.submit(self.recorder.shutdown)
        self.recorder = self._make_recorder()
        if self.cfg["engine"] != "groq":
            self._ensure_local()
        self.tray.refresh()
        self.overlay.post("done", "設定已重新載入")

    def open_config(self) -> None:
        os.startfile(CONFIG_PATH)

    def open_history(self) -> None:
        HISTORY_PATH.touch(exist_ok=True)
        os.startfile(HISTORY_PATH)

    def open_log(self) -> None:
        os.startfile(LOG_PATH)

    def open_fb(self) -> None:
        webbrowser.open(FB_URL)

    def show_about(self) -> None:
        if self._dialog_open:
            return
        self._dialog_open = True
        try:
            dialogs.show_about(self.root)
        finally:
            self._dialog_open = False

    def quit(self) -> None:
        log.info("TypeShen 結束")
        self.hotkeys.stop()
        self.tray.stop()
        self.recorder.shutdown()
        self._jobs.put(None)
        self.root.after(100, self.root.destroy)
