"""提示音：在記憶體中合成短促的音效，不需要外部音檔。"""
from __future__ import annotations

import io
import math
import struct
import threading
import wave
import winsound


def _tone(freqs: list[float], dur: float = 0.06, vol: float = 0.18, sr: int = 22050) -> bytes:
    frames = bytearray()
    for f in freqs:
        n = int(sr * dur)
        for i in range(n):
            env = min(1.0, i / (sr * 0.004), (n - i) / (sr * 0.012))
            frames += struct.pack("<h", int(32767 * vol * env * math.sin(2 * math.pi * f * i / sr)))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(bytes(frames))
    return buf.getvalue()


_SOUNDS = {
    "start": _tone([660, 990]),
    "stop": _tone([990, 660]),
    "error": _tone([330, 260], dur=0.12),
}


def play(name: str) -> None:
    data = _SOUNDS.get(name)
    if data:
        threading.Thread(
            target=winsound.PlaySound, args=(data, winsound.SND_MEMORY), daemon=True
        ).start()
