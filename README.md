# AMR 手部分析（MediaPipe）

人機交接實驗的影片分析工具：情境影片 → 每格手部 21 點座標 → 人工標記每部 3 次交接 → 切出 Trial → 手腕速度與手掌朝向。

全部在 `AMR_Windows11.ipynb` 裡逐格執行，程式放在 `amr_tools/`。

## 目錄結構

```
amr/
├── AMR_Windows11.ipynb      ← 從這裡開始，逐格按 ▶
├── amr_tools/               ← 程式（筆記本用 from amr_tools import ...）
│   ├── naming.py            影片命名、資料夾、人工標記表
│   ├── video.py             解碼影片、預覽影格
│   ├── extract.py           MediaPipe 手部 21 點／姿勢（肩肘腕）提取
│   ├── trials.py            檢查標記、切出 Trial
│   └── metrics.py           手腕速度、手掌朝向
├── tests/                   自動測試（不需影片）
├── condition_reference.csv  情境代碼對照表
├── requirements.txt         執行所需套件
└── requirements-dev.txt     加上測試工具
```

下列資料夾由筆記本第 1 格自動建立。裡面是影片和受試者資料，**不會上傳到 GitHub**：

| 資料夾 | 內容 |
|---|---|
| `01_Raw_Videos/` | 原始情境影片 |
| `02_Landmarks_CSV/` | 每部影片的 21 點座標、影格狀態、完成紀錄；`Trials/` 是切好的交接 |
| `03_Trial_Annotations/` | 人工標記表 `trial_annotations.csv` |
| `04_Trial_Features/` | Trial 摘要表、指標 CSV |
| `05_Test_Videos/` | 試拍、測試用影片（不屬於正式情境） |
| `06_Test_Results/` | 測試影片的輸出與截圖，每次測試一個子資料夾 |
| `models/` | 第一次執行時自動下載的 MediaPipe 模型 |

## 1. 取得程式（GitHub Desktop）

1. 到 https://desktop.github.com/ 安裝 GitHub Desktop，用自己的 GitHub 帳號登入。
2. File → Clone repository → URL 分頁貼上 `https://github.com/kev0623/amr` → 選一個本機位置 → Clone。
3. 之後**每次上課或分析前**按 **Fetch origin**，有更新就按 **Pull origin**。不要再用手動換檔的方式更新。

從舊版資料夾搬過來時，把 `01_Raw_Videos`～`06_Test_Results` 和 `models` 複製到新資料夾。`.venv` 跟資料夾路徑綁在一起，要在新資料夾照第 2 節重建一次。

## 2. 安裝（Windows 11）

1. 從 https://code.visualstudio.com/download 安裝 VS Code。一般 Intel／AMD 電腦選 Windows x64，Windows ARM 電腦選 Arm64。
2. 從 https://www.python.org/downloads/ 安裝 **Python install manager**。
3. 在 VS Code 左邊的擴充功能安裝 Microsoft 發行的 **Python** 與 **Jupyter**。
4. VS Code「檔案 → 開啟資料夾」，開啟 clone 下來的 `amr` 資料夾。
5. 「終端機 → 新增終端機」，一次貼一行，等上一行完成再執行下一行：

```powershell
pymanager install 3.12
pymanager exec -V:3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

這些指令直接呼叫 `.venv` 裡的 Python，不用執行 Activate.ps1，也不用改 PowerShell 的執行政策。已經用舊版 py 啟動器裝好 Python 3.12 的話，可以用 `py -3.12 -m venv .venv` 建立環境，再執行最後兩行。

6. 打開 `AMR_Windows11.ipynb`，右上角 Select Kernel → Select Another Kernel → Python Environments → 選 `.venv`。沒看到 `.venv` 的話，關掉資料夾再重新開啟，或用命令面板 Python: Select Interpreter 指向 `.venv\Scripts\python.exe`。
7. 執行第 1 格，看到「環境檢查通過」後再放影片。

## 3. 影片放置與命名

把影片放進 `01_Raw_Videos`，檔名格式為「三位以上受試者編號_情境代碼」，例如 `001_N01.mp4`、`001_E01.MOV`、`001_N01_up.mp4`。

- 一部影片包含三次交接，檔名不加 T1／T2／T3。
- 情境代碼在所有受試者間固定，跟拍攝先後無關。完整對照見 `condition_reference.csv`（E01＝等速提前釋放、E02＝等速錯過交接……；N01、N02、E01～E06 的燈光狀態尚待確認）。
- 也接受少一個底線的 `001N01_up`，以及舊版的 `P01_C01`。**建議統一用 `001_N01_up`**。程式不會改名或移動原影片。
- 支援 MP4／MOV／AVI／MKV，大小寫都可以。保留原副檔名，不要用改副檔名的方式冒充轉檔。
- 同一受試者、同一情境只能有一部影片；同時出現 `001_N01_up` 和 `001N01_up` 時，程式會要求先刪掉其中一部。

試拍或測試用的影片請放 `05_Test_Videos`，不要放進 `01_Raw_Videos`。

## 4. 筆記本操作順序

| 段落 | 做什麼 |
|---|---|
| 1 | 環境檢查、建立資料夾 |
| 2 | 讀取影片清單，建立或補齊標記表。重跑會保留已填的內容；新增影片時會追加資料列，並先備份原表 |
| 3 | 用 `SECOND` 指定秒數，預覽那一格畫面。方向不對時在 `ROTATIONS` 填順時針 90／180／270 |
| 4 | MediaPipe 提取 21 點。`RUN_ALL=False` 只跑 `TEST_VIDEO`，確認沒問題後改 `True` 跑全部 |
| 5 | 在關鍵時刻疊點檢查追蹤與左右手。`hand_index` 只是那一格的輸出順序，不代表固定是哪個人的手 |
| 5b | （選用）姿勢提取，用來抓手肘。**俯拍影片不適用**，見第 8 節 |
| 6 | 用 Excel 填好標記表，存成 **CSV UTF-8**，關閉 Excel 後切出 Trial |
| 7 | 選一部影片、一次交接，畫出手腕速度與手掌朝向 |
| 8 | 輸出說明 |

Excel 注意事項：participant 欄設成文字格式才能保留 `001`。如果 Excel 已經存成 `1`，程式會在數值和影片檔名相符時補回前導零（不會把 002 改成 001）。不要改動 video 欄位。

## 5. 標記表怎麼填

| 欄位 | 意義 |
|---|---|
| start_s | 保留範圍的起點，例如提示前 1 秒。要確認這段是有效的等待期 |
| cue_s | 提示真正開始的時間，不是手開始動的時間 |
| end_s | 保留範圍的終點，例如交接完成後 0.5 秒。不能超出影片，也不能包含下一次交接 |
| hand | 要分析的 MediaPipe 左右手標籤：Left 或 Right，必須對照畫面確認 |
| hand_move_s | 選填，人工標記手開始持續移動的時間 |
| complete_s | 選填，依事先定義的標準，標記交接完成的時間 |
| cue_type | 提示種類，由研究者自行填寫 |
| notes | 遮擋、交接失敗或其他備註 |

- 一部影片三列，trial 填 1／2／3。每列要滿足 `0 ≤ start_s ≤ cue_s < end_s`，三段依時間先後排列、互不重疊。不要直接平均切成三段。
- 時間填原影片的秒數，例如 1 分 12.5 秒填 `72.5`。
- 範例（不是實際資料）：start_s=4、cue_s=5、end_s=9，表示保留 4 ≤ t < 9 秒。hand_move_s=5.38、complete_s=8.5 時，反應時間是 0.38 秒，提示到完成是 3.5 秒。
- 沒有提示的情境要另外訂一個可比較的參考事件，不能隨便填 cue_s。交接失敗、沒有完成事件時，complete_s 留空並寫備註，不要編一個完成時間。

**時間基準**：程式用解碼影格的 presentation timestamp，第一格設為 0 秒，不用 frame ÷ FPS 推算，所以可變影格率的影片也不會算錯。請以預覽顯示的時間為準。音訊軟體或外部裝置的零點不同時要先對齊，程式不會自動同步多台裝置。

## 6. 輸出檔案

**`02_Landmarks_CSV/<影片>_landmarks.csv`**：一列 = 一格 × 一隻手 × 一個點（每格每隻手 21 列）。

| 欄位 | 意義 |
|---|---|
| frame、time_s | 第幾格、第幾秒（第一格是 0 秒） |
| hand、handedness_score | 模型判斷的左右手和信心分數（不是座標的準確度） |
| hand_index | 那一格的輸出順序，不能當成固定的身分 |
| landmark_id | 0～20：0 手腕、5 食指根、9 中指根、13 無名指根、17 小指根，4／8／12／16／20 是指尖 |
| x、y | 影像正規化座標（0～1） |
| x_px、y_px | 像素座標，算速度、朝向用這兩欄 |
| z | 相對手腕的模型深度估計值，不是到相機的距離 |

- **`<影片>_frame_status.csv`**：每一格都有一列，沒抓到手也會記錄（`n_hands=0`）。不能把沒抓到當成沒有動。
- **`<影片>_metadata.json`**：時間基準、模型雜湊、套件版本、來源檔案資訊。只有完整跑完才會產生，所以它就是完成紀錄。
- **`<影片>_pose.csv`**（選用）：左右肩、肘、腕的座標，以及 visibility、presence。
- **`Trials/<時間編號>/`**：每個 Trial 的座標、影格狀態，以及這次用的標記表。每次切分都存在新資料夾。
- **`04_Trial_Features/trial_summary_<時間編號>.csv`**：一列一個 Trial，包含人工反應時間（`hand_move_s − cue_s`）、提示到完成時間（`complete_s − cue_s`）和指定手的覆蓋率。覆蓋率只代表那個左右手標籤在多少格裡剛好出現一隻，不保證身分或座標正確。
- **`04_Trial_Features/<影片>_T<編號>_metrics.csv`**：第 7 段算出的每格手腕速度與手掌朝向。

## 7. 指標：伸手與翻掌

| 指標 | 算法 | 單位 |
|---|---|---|
| 手腕速度 `wrist_speed_px_s` | 0 號點在相鄰兩格之間移動的距離 ÷ 時間差 | 像素/秒 |
| 手掌朝向 `palm_orientation` | 0→5、0→17 兩個向量的 2D 叉積 ÷ 兩個向量的長度 | -1～1 |

- 手心和手背對著相機時，手掌朝向的**正負號相反，所以正負號反轉代表翻掌**。哪個正負號對應手心朝上，要先對照畫面確認一次。
- 同一格出現兩隻同標籤的手（例如兩隻都標成 Right）時，無法判斷哪一隻才對，整格排除並回報排除的格數。
- 中間有漏抓的格時，那一段的速度留空，不跨格估算。
- 只有一兩格的突然跳動（速度暴衝、正負號閃一下又回來），多半是追蹤出錯。先回去看疊點畫面，再決定要不要相信。
- 這兩個指標都是在影像平面上算的。像素速度不能直接換成公尺/秒；要算翻了幾度需要 z，但 z 是模型估計值。
- **動作起點門檻、平滑方式還沒訂。** 要看過多部影片的實際資料、對照文獻定義後再決定，並在正式收資料前固定下來。

## 8. 手肘（姿勢模型）

手部模型只有 21 點，到手腕為止。要手肘必須另外跑姿勢模型（筆記本第 5b 段，`RUN_POSE=True`）。

**俯拍影片不適用**：2026-12 用俯拍測試影片實測，full 模型 77 格只偵測到 2 格；heavy 模型把門檻降到 0.2 後偵測到 25 格，但抽查的格數位置全錯，點都落在頭髮或背上。原因是模型要靠臉和軀幹定位人，俯拍時臉被頭髮擋住，手肘又包在外套裡。要分析前臂角度，必須加一台側拍或斜前方 45° 的相機，畫面要拍到臉、肩、肘。

姿勢模型的 left/right 是受試者本人的左右，跟手部模型的 Left/Right 定義不同，不能直接對應。要對應同一隻手臂，可以比較姿勢的手腕（15/16）和手部 0 號點在同一格的像素距離。

## 9. 研究用途注意事項

- 同一位受試者的 42 次交接是重複測量，不是 42 位獨立受試者。
- 每個 Trial 摘要預設是 `pending_visual_review`，需要人工核對追蹤與事件。
- 正式收資料前要固定套件版本和分析規則。完整跑通後，在終端機保存當下的版本：

```powershell
.\.venv\Scripts\python.exe -m pip freeze > requirements-used.txt
```

## 10. 常見問題

| 畫面訊息 | 優先檢查 |
|---|---|
| 找不到 pymanager | 裝的是 Python install manager 嗎？裝完要關掉再重開 VS Code |
| 找不到 requirements.txt | VS Code 開啟的資料夾裡，有沒有同時看到 README、amr_tools 資料夾、requirements.txt？ |
| No module named mediapipe | 筆記本核心有沒有選到這個資料夾的 .venv？套件有沒有安裝成功？ |
| No module named amr_tools | VS Code 開的是不是整個 amr 資料夾？筆記本要放在 amr_tools 資料夾旁邊 |
| 無法下載模型 | 確認網路連得到 storage.googleapis.com。影片不需要上傳 |
| CSV PermissionError | 先關掉 Excel 裡開著的 CSV，再重跑 |
| 原影片已改變／舊結果不同 | 確認原檔和旋轉設定後，用 OVERWRITE=True 重跑提取 |
| 很多格沒抓到手 | 檢查手的大小、模糊、遮擋和照明，先看疊點畫面 |
| 指標排除很多格 | 那段時間兩隻手被標成同一邊。用第 5 段疊點檢查，考慮改用另一個標籤或備註 |

## 11. 測試（改程式的人）

不需要影片，用合成資料檢查命名解析、手腕速度、手掌朝向和同標籤排除：

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest tests
```

macOS 改成 `.venv/bin/python -m pytest tests`。

## 驗證範圍

- `tests/` 的自動測試全部通過。
- 2026-12 在 macOS（mediapipe 1.3.0）用測試影片從筆記本第 1 格跑到第 7 段，提取、預覽、Trial 切分、指標都正常。
- 001_E01 已經在 Windows（mediapipe 1.2.3）上完整提取過，見該影片的 metadata。
- 不同 MediaPipe 版本的座標可能有些微差異，同一批資料請用同一個版本處理。

## 參考

- https://developers.google.com/edge/mediapipe/solutions/vision/hand_landmarker/python
- https://developers.google.com/edge/mediapipe/solutions/vision/pose_landmarker/python
- https://developers.google.com/edge/mediapipe/solutions/setup_python
- https://docs.python.org/3/using/windows.html
- https://code.visualstudio.com/docs/datascience/jupyter-kernel-management
- https://pyav.org/docs/stable/api/frame.html
