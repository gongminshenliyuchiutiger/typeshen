"""簡單的 Tk 對話框（必須在主執行緒呼叫）。"""
from __future__ import annotations

import tkinter as tk
import webbrowser
from tkinter import ttk

from PIL import Image, ImageTk

from . import __version__
from .config import COPYRIGHT_TEXT, FB_NAME, FB_URL, find_asset

KEYS_URL = "https://console.groq.com/keys"


def _set_window_icon(win: tk.Toplevel) -> None:
    ico = find_asset("typeshen.ico")
    if ico is not None:
        try:
            win.iconbitmap(default=str(ico))
        except Exception:
            pass


def _add_brand_footer(parent: ttk.Frame, win: tk.Toplevel) -> None:
    """在視窗下方加上 FB 粉絲專頁連結與版權聲明。"""
    ttk.Separator(parent, orient="horizontal").pack(fill="x", pady=(14, 10))

    fb_row = ttk.Frame(parent)
    fb_row.pack(anchor="center")

    fb_path = find_asset("fb_icon.png")
    if fb_path is not None:
        try:
            fb_img = Image.open(fb_path).convert("RGBA").resize((18, 18), Image.Resampling.LANCZOS)
            fb_photo = ImageTk.PhotoImage(fb_img, master=win)
            icon_lbl = ttk.Label(fb_row, image=fb_photo, cursor="hand2")
            icon_lbl.image = fb_photo  # 保留參考避免被 GC 回收
            icon_lbl.pack(side="left", padx=(0, 6))
            icon_lbl.bind("<Button-1>", lambda e: webbrowser.open(FB_URL))
        except Exception:
            pass

    fb_link = ttk.Label(
        fb_row,
        text=f"FB 粉絲專頁：{FB_NAME}",
        foreground="#1877F2",
        cursor="hand2",
        font=("Microsoft JhengHei UI", 9, "bold"),
    )
    fb_link.pack(side="left")
    fb_link.bind("<Button-1>", lambda e: webbrowser.open(FB_URL))
    fb_link.bind("<Enter>", lambda e: fb_link.configure(font=("Microsoft JhengHei UI", 9, "bold underline")))
    fb_link.bind("<Leave>", lambda e: fb_link.configure(font=("Microsoft JhengHei UI", 9, "bold")))

    copy_lbl = ttk.Label(
        parent,
        text=COPYRIGHT_TEXT,
        foreground="#6e6e73",
        font=("Microsoft JhengHei UI", 8),
    )
    copy_lbl.pack(anchor="center", pady=(4, 0))


def _center(top: tk.Toplevel) -> None:
    top.update_idletasks()
    x = (top.winfo_screenwidth() - top.winfo_width()) // 2
    y = (top.winfo_screenheight() - top.winfo_height()) // 3
    top.geometry(f"+{x}+{y}")


def ask_api_key(root: tk.Tk, current: str = "") -> str | None:
    top = tk.Toplevel(root)
    top.title("TypeShen － 設定 Groq API 金鑰")
    top.attributes("-topmost", True)
    top.resizable(False, False)
    _set_window_icon(top)

    frm = ttk.Frame(top, padding=18)
    frm.pack(fill="both", expand=True)
    ttk.Label(frm, text="不填金鑰也能使用（離線辨識）。").pack(anchor="w")
    ttk.Label(frm, text="填入 Groq 金鑰後可改用雲端辨識（更準）並開啟 AI 潤飾（去贅字、修口誤）。").pack(anchor="w", pady=(4, 0))
    ttk.Label(frm, text="免費申請網址（留空並儲存可清除金鑰）：").pack(anchor="w", pady=(4, 0))
    link = ttk.Label(frm, text=KEYS_URL, foreground="#0a84ff", cursor="hand2")
    link.pack(anchor="w", pady=(2, 10))
    link.bind("<Button-1>", lambda e: webbrowser.open(KEYS_URL))

    var = tk.StringVar(value=current)
    ent = ttk.Entry(frm, textvariable=var, width=56, show="•")
    ent.pack(fill="x")
    show = tk.BooleanVar(value=False)
    ttk.Checkbutton(
        frm, text="顯示金鑰", variable=show,
        command=lambda: ent.configure(show="" if show.get() else "•"),
    ).pack(anchor="w", pady=(6, 0))

    result: dict = {"v": None}

    def ok(*_):
        result["v"] = var.get().strip()  # 空字串代表清除金鑰
        top.destroy()

    btns = ttk.Frame(frm)
    btns.pack(fill="x", pady=(12, 0))
    ttk.Button(btns, text="取消", command=top.destroy).pack(side="right")
    ttk.Button(btns, text="儲存", command=ok).pack(side="right", padx=6)

    _add_brand_footer(frm, top)

    top.bind("<Return>", ok)
    top.bind("<Escape>", lambda e: top.destroy())

    _center(top)
    top.lift()
    top.focus_force()
    ent.focus_set()
    top.grab_set()
    root.wait_window(top)
    return result["v"]


def show_about(root: tk.Tk) -> None:
    """顯示「關於 TypeShen」視窗，含新圖示、FB 粉專連結與版權資訊。"""
    top = tk.Toplevel(root)
    top.title("關於 TypeShen")
    top.attributes("-topmost", True)
    top.resizable(False, False)
    _set_window_icon(top)

    frm = ttk.Frame(top, padding=(28, 22, 28, 18))
    frm.pack(fill="both", expand=True)

    img_path = find_asset("typeshen_idle.png")
    if img_path is not None:
        try:
            logo = Image.open(img_path).convert("RGBA").resize((104, 104), Image.Resampling.LANCZOS)
            photo = ImageTk.PhotoImage(logo, master=top)
            lbl = ttk.Label(frm, image=photo)
            lbl.image = photo
            lbl.pack(anchor="center", pady=(0, 8))
        except Exception:
            pass

    ttk.Label(frm, text="TypeShen 語音輸入", font=("Microsoft JhengHei UI", 14, "bold")).pack(anchor="center")
    ttk.Label(frm, text=f"版本 {__version__}", foreground="#6e6e73", font=("Microsoft JhengHei UI", 9)).pack(anchor="center", pady=(2, 10))
    ttk.Label(
        frm,
        text="按住快捷鍵（預設 右 Ctrl）說話，放開後自動輸入文字。\n支援離線 SenseVoice 辨識與 Groq 雲端 AI 潤飾。",
        justify="center",
        font=("Microsoft JhengHei UI", 9),
    ).pack(anchor="center")

    _add_brand_footer(frm, top)

    ttk.Button(frm, text="關閉", command=top.destroy).pack(anchor="center", pady=(12, 0))
    top.bind("<Escape>", lambda e: top.destroy())

    _center(top)
    top.lift()
    top.focus_force()
    top.grab_set()
    root.wait_window(top)
