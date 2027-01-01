"""打包綠色版：python build.py  →  dist\\TypeShen.exe（單一檔案，內含離線模型）

需要先：
  pip install -r requirements.txt pyinstaller
  模型放在 models\\sense-voice\\（model.int8.onnx、tokens.txt），沒有的話本程式會自動下載
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MODEL_DIR = ROOT / "models" / "sense-voice"
HF = "https://huggingface.co/csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17/resolve/main"
ASSETS_DIR = ROOT / "assets"
ICON = ASSETS_DIR / "typeshen.ico"


def ensure_model() -> None:
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    for name in ("tokens.txt", "model.int8.onnx"):
        dst = MODEL_DIR / name
        if not dst.exists():
            print(f"下載模型 {name} …")
            urllib.request.urlretrieve(f"{HF}/{name}", dst)


def ensure_icon() -> None:
    if ICON.exists():
        print(f"使用現有圖示：{ICON}")
        return
    sys.path.insert(0, str(ROOT))
    from typeshen.tray import make_icon

    ICON.parent.mkdir(exist_ok=True)
    img = make_icon("#5e5ce6").resize((256, 256))
    img.save(ICON, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])


def build() -> None:
    sep = ";"  # Windows
    args = [
        sys.executable, "-m", "PyInstaller", str(ROOT / "launcher.py"),
        "--name", "TypeShen",
        "--onefile",
        "--windowed",
        "--noconfirm",
        "--clean",
        "--icon", str(ICON),
        "--add-data", f"{MODEL_DIR}{sep}models/sense-voice",
        "--add-data", f"{ASSETS_DIR}{sep}assets",
        "--collect-binaries", "sherpa_onnx",
        "--collect-data", "opencc",
        "--hidden-import", "pystray._win32",
        "--hidden-import", "pynput.keyboard._win32",
        "--hidden-import", "pynput.mouse._win32",
        "--exclude-module", "matplotlib",
        "--exclude-module", "pytest",
        "--distpath", str(ROOT / "dist"),
        "--workpath", str(ROOT / "build"),
        "--specpath", str(ROOT / "build"),
    ]
    subprocess.run(args, check=True, cwd=ROOT)
    shutil.copy(ROOT / "使用說明.txt", ROOT / "dist" / "使用說明.txt")
    exe = ROOT / "dist" / "TypeShen.exe"
    print(f"\n完成：{exe}（{exe.stat().st_size / 1024 / 1024:.0f} MB）")


if __name__ == "__main__":
    ensure_model()
    ensure_icon()
    build()
