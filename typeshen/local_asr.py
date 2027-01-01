"""離線語音辨識：SenseVoice（sherpa-onnx），不需要網路與 API 金鑰。"""
from __future__ import annotations

import logging
import os
import re
import sys
import threading
from pathlib import Path

import numpy as np

from .config import APP_BASE

log = logging.getLogger(__name__)

MODEL_SUBDIR = Path("models") / "sense-voice"


def find_model_dir() -> Path | None:
    """依序尋找模型：exe 旁邊（可自行替換）→ exe 內嵌 → 原始碼專案目錄。"""
    candidates = [APP_BASE / MODEL_SUBDIR]
    if hasattr(sys, "_MEIPASS"):
        candidates.append(Path(sys._MEIPASS) / MODEL_SUBDIR)
    candidates.append(Path(__file__).resolve().parent.parent / MODEL_SUBDIR)
    for d in candidates:
        if (d / "tokens.txt").exists() and _model_file(d):
            return d
    return None


def _model_file(d: Path) -> Path | None:
    for name in ("model.int8.onnx", "model.onnx"):
        if (d / name).exists():
            return d / name
    return None


class LocalEngine:
    """背景載入模型；第一次辨識時若還沒載入完成會等待。"""

    def __init__(self, language: str = "auto"):
        self.language = language if language in ("auto", "zh", "en", "ja", "ko", "yue") else "auto"
        self._recognizer = None
        self._error: Exception | None = None
        self._ready = threading.Event()
        self._lock = threading.Lock()

    @property
    def available(self) -> bool:
        return find_model_dir() is not None

    def load_async(self) -> None:
        threading.Thread(target=self._load, name="model-loader", daemon=True).start()

    def _load(self) -> None:
        try:
            import sherpa_onnx

            d = find_model_dir()
            if d is None:
                raise FileNotFoundError("找不到離線模型（models/sense-voice）")
            log.info("載入離線模型：%s", d)
            self._recognizer = sherpa_onnx.OfflineRecognizer.from_sense_voice(
                model=str(_model_file(d)),
                tokens=str(d / "tokens.txt"),
                num_threads=max(1, min(4, (os.cpu_count() or 2) // 2)),
                language=self.language,
                use_itn=True,  # 自動加標點、數字正規化
            )
            log.info("離線模型載入完成")
        except Exception as e:
            log.exception("離線模型載入失敗")
            self._error = e
        finally:
            self._ready.set()

    def transcribe(self, samples: np.ndarray, sample_rate: int) -> str:
        if not self._ready.is_set() and self._recognizer is None and self._error is None:
            if not self._ready.wait(timeout=60):
                raise RuntimeError("離線模型載入逾時")
        if self._recognizer is None:
            raise RuntimeError(f"離線模型無法使用：{self._error}")
        with self._lock:
            stream = self._recognizer.create_stream()
            stream.accept_waveform(sample_rate, samples.astype(np.float32))
            self._recognizer.decode_stream(stream)
            return basic_cleanup(stream.result.text)


# 沒有 AI 潤飾時的簡易清理：去掉明顯的語助詞、整理標點
_FILLERS = re.compile(r"(?:(?<=^)|(?<=[，。！？、,.!?\s]))(?:嗯+|呃+|额+|額+|欸+|唉+)[，、,。\s]*")
_DUP_PUNCT = re.compile(r"([，。！？、])\1+")


def basic_cleanup(text: str) -> str:
    t = (text or "").strip()
    t = _FILLERS.sub("", t)
    t = _DUP_PUNCT.sub(r"\1", t)
    t = re.sub(r"[，、]+([。！？])", r"\1", t)
    t = t.lstrip("，。、,. ")
    return t.strip()
