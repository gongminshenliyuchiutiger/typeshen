"""麥克風錄音（sounddevice），輸出 float32 單聲道樣本。"""
from __future__ import annotations

import io
import logging
import threading
import wave

import numpy as np
import sounddevice as sd

log = logging.getLogger(__name__)


class Recorder:
    def __init__(self, sample_rate: int = 16000, device=None, keep_open: bool = False):
        self.requested_rate = int(sample_rate)
        self.sample_rate = int(sample_rate)
        self.device = device
        self.keep_open = keep_open
        self.level = 0.0  # 目前音量（RMS），給浮動視窗畫音量條
        self._chunks: list[np.ndarray] = []
        self._lock = threading.Lock()
        self._stream: sd.InputStream | None = None
        self._capturing = False

    # ---- 內部 ----
    def _callback(self, indata, frames, time_info, status):  # 音訊執行緒
        if status:
            log.debug("音訊狀態：%s", status)
        if not self._capturing:
            return
        mono = indata[:, 0].copy()
        with self._lock:
            self._chunks.append(mono)
        self.level = float(np.sqrt(np.mean(mono * mono))) if len(mono) else 0.0

    def _open(self) -> None:
        if self._stream is not None:
            return
        kwargs = dict(channels=1, dtype="float32", device=self.device, callback=self._callback)
        try:
            self._stream = sd.InputStream(samplerate=self.requested_rate, **kwargs)
            self.sample_rate = self.requested_rate
        except Exception:
            # 部分裝置不支援 16kHz，改用裝置預設取樣率（Whisper 可接受任何取樣率）
            info = sd.query_devices(self.device, "input")
            self.sample_rate = int(info["default_samplerate"])
            log.info("改用裝置預設取樣率 %s Hz", self.sample_rate)
            self._stream = sd.InputStream(samplerate=self.sample_rate, **kwargs)
        self._stream.start()

    def _close(self) -> None:
        if self._stream is None:
            return
        try:
            self._stream.stop()
            self._stream.close()
        except Exception:
            log.exception("關閉音訊串流失敗")
        finally:
            self._stream = None

    # ---- 公開 API ----
    def warmup(self) -> None:
        """keep_open 模式下，預先開啟麥克風以消除起始延遲。"""
        if self.keep_open:
            self._open()

    def start(self) -> None:
        with self._lock:
            self._chunks = []
        self._capturing = True
        try:
            self._open()
        except Exception:
            self._capturing = False
            raise

    def stop(self) -> np.ndarray:
        self._capturing = False
        if not self.keep_open:
            self._close()
        with self._lock:
            data = np.concatenate(self._chunks) if self._chunks else np.zeros(0, np.float32)
            self._chunks = []
        self.level = 0.0
        return data

    def shutdown(self) -> None:
        self._capturing = False
        self._close()


def has_speech(samples: np.ndarray, sample_rate: int, threshold: float) -> bool:
    """簡易語音偵測：至少約 90ms 的音框超過門檻才算有講話，避免 Whisper 對靜音產生幻覺。"""
    win = max(1, int(sample_rate * 0.03))
    n = len(samples) // win
    if n == 0:
        return False
    frames = samples[: n * win].reshape(n, win)
    rms = np.sqrt(np.mean(frames * frames, axis=1))
    return int(np.count_nonzero(rms >= threshold)) >= 3


def to_wav_bytes(samples: np.ndarray, sample_rate: int) -> bytes:
    pcm = (np.clip(samples, -1.0, 1.0) * 32767).astype("<i2")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        w.writeframes(pcm.tobytes())
    return buf.getvalue()
