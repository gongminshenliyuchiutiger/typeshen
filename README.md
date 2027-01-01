# TypeShen 🎙️ — 類 Typeless 的 Windows 語音輸入工具

在**任何程式**裡，按住快捷鍵說話、放開後，AI 會把你的話整理成通順的繁體中文，並自動貼到游標所在位置。

```
按住 右Ctrl ──► 錄音 ──► 辨識（離線 SenseVoice 或 Groq Whisper）──► AI 潤飾（選用）──► 貼到游標位置
```

## 兩種辨識引擎

| | 離線 SenseVoice（預設） | Groq 雲端 |
|---|---|---|
| 金鑰 | **不需要** | 需要（免費申請） |
| 網路 | 不需要 | 需要 |
| 中文準確度 | 高，自動加標點 | 更高 |
| AI 潤飾（去贅字、修口誤） | 簡易規則清理 | ✅ 完整 LLM 潤飾 |
| 隱私 | 語音不離開電腦 | 語音傳到 Groq |

`engine: "auto"`（預設）會在有金鑰時用 Groq、沒有時用離線；Groq 連線失敗時也會自動改用離線。

## 功能

- **全域快捷鍵**：預設按住「右 Ctrl」說話，放開即送出（也可切換成「按一下開始／再按一下結束」）
- **極快辨識**：使用 Groq 的 `whisper-large-v3-turbo`，通常 1 秒內完成
- **AI 潤飾**：移除「嗯、那個、就是」、處理改口（「三點，不對，四點」→「四點」）、補全形標點、口述列點自動轉條列
- **保證繁體**：最後經 OpenCC `s2twp` 轉為台灣繁體用語
- **浮動狀態列**：螢幕下方顯示「聆聽中（含音量條）／整理中／已輸入」，不搶焦點
- **自訂詞彙**：人名、專有名詞辨識更準確
- **安全機制**：按 `Esc` 取消；按住時若按了其他鍵（如 右Ctrl+C）自動取消；靜音不送出、過濾 Whisper 幻覺字幕
- **歷史紀錄**：每次輸入的原文與潤飾結果都存在 `history.jsonl`

## 打包成綠色版（單一 exe）

```powershell
.venv\Scripts\python.exe -m pip install pyinstaller
.venv\Scripts\python.exe build.py
```

產出 `dist\TypeShen.exe`（內含離線模型）與 `dist\使用說明.txt`，直接分享即可。
綠色版的設定存在 exe 旁的 `TypeShen_data\`，不寫入系統。

## 安裝與啟動（原始碼）

1. 安裝 [Python 3.10+](https://www.python.org/downloads/)（安裝時勾選 *Add to PATH*）
2. 執行 `python build.py` 或手動把 SenseVoice 模型放到 `models\sense-voice\`
3. 雙擊 **`run.bat`**（第一次會自動建立虛擬環境並安裝套件）
4. （選用）從系統匣設定 Groq API 金鑰：<https://console.groq.com/keys>
5. 點到任何輸入框 → **按住右 Ctrl 說話 → 放開**，完成！

> 想看即時記錄檔除錯：在終端機執行 `run.bat debug`

### 開機自動啟動

按 `Win + R` 輸入 `shell:startup`，把 `run.bat` 的**捷徑**放進去即可。

## 系統匣選單

右下角麥克風圖示（錄音時變紅）右鍵可以：切換模式、開關 AI 潤飾／提示音、設定 API 金鑰、開啟設定檔、查看歷史紀錄、結束程式。

## 設定檔

位置：綠色版為 `TypeShen_data\config.json`；原始碼執行為 `%APPDATA%\TypeShen\config.json`（修改後從選單點「重新載入設定」）

| 欄位 | 說明 | 預設 |
|---|---|---|
| `engine` | `auto` / `local` 離線 / `groq` 雲端 | `auto` |
| `local_language` | 離線辨識語言：`auto`、`zh`、`en`、`ja`、`ko`、`yue` | `auto` |
| `hotkey` | 快捷鍵：`ctrl_r`、`f9`、`caps_lock`、`scroll_lock`、`pause`、`insert`、`alt_r`… | `ctrl_r` |
| `mode` | `hold` 按住說話 / `toggle` 切換 | `hold` |
| `refine_enabled` | 是否使用 AI 潤飾 | `true` |
| `refine_model` | Groq 上的對話模型 | `llama-3.3-70b-versatile` |
| `refine_prompt_extra` | 額外潤飾要求，例如「語氣正式一點」 | `""` |
| `stt_model` | 辨識模型（`whisper-large-v3` 較準、`-turbo` 較快） | `whisper-large-v3-turbo` |
| `dictionary` | 自訂詞彙，例如 `["TypeShen", "龔民申"]` | `[]` |
| `insert_method` | `paste` 剪貼簿貼上 / `type` 模擬打字 | `paste` |
| `restore_clipboard` | 貼上後還原原本的剪貼簿文字 | `true` |
| `keep_mic_open` | 麥克風常駐開啟，消除開頭被切掉的問題（Windows 會一直顯示麥克風使用中） | `false` |
| `silence_threshold` | 靜音門檻，麥克風很小聲時可調低 | `0.006` |
| `input_device` | 麥克風裝置編號或名稱，`null` 為系統預設 | `null` |

## 專案結構

```
typeshen/
├── main.py       進入點（DPI、單一執行個體、記錄檔）
├── app.py        主控制器：快捷鍵 → 錄音 → 辨識 → 潤飾 → 貼上
├── hotkey.py     全域快捷鍵（pynput）
├── recorder.py   麥克風錄音與靜音偵測（sounddevice）
├── groq_api.py   Groq Whisper 辨識與 AI 潤飾
├── local_asr.py  離線 SenseVoice 辨識（sherpa-onnx）
├── inserter.py   貼到游標位置（剪貼簿 + Ctrl+V）
├── overlay.py    浮動狀態列（Tkinter，不搶焦點、滑鼠穿透）
├── tray.py       系統匣圖示與選單（pystray）
├── dialogs.py    API 金鑰設定視窗
├── sounds.py     合成提示音
└── config.py     設定檔
```

## 已知限制

- 無法貼到「以系統管理員身分執行」的程式中（Windows 權限限制），除非 TypeShen 也以系統管理員執行
- `paste` 模式只會還原剪貼簿中的**文字**，若原本複製的是圖片會被覆蓋
- 需要網路連線的只有 Groq 模式；離線模式完全在本機運作
- 單一 exe 每次啟動都要先解壓縮模型到暫存資料夾，啟動約需數秒
