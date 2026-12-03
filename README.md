# Windows 11：MediaPipe 手部分析入門

這份套件處理：14 部情境影片 → 每隻手 21 個關鍵點 CSV → 人工標記每部 3 次交接 → 依時間切成 42 次 Trial。

**本版已支援 001_N01、001_E01、001_N01_up 等檔名與受試者前導零。**

## 1. 安裝

1. 從 https://code.visualstudio.com/download 安裝 VS Code。一般 Intel／AMD 電腦選 Windows x64；Windows ARM 電腦選 Arm64。
2. 從 https://www.python.org/downloads/ 安裝 **Python install manager**。下面用它安裝 Python 3.12 的可用修補版本。
3. 在 VS Code 左邊的擴充功能安裝 Microsoft 發行的 **Python** 與 **Jupyter**。
4. 將本壓縮檔完整解壓縮，保留整個 AMR_Windows11 資料夾；在 VS Code 用「檔案 → 開啟資料夾」開啟它。
5. 選「終端機 → 新增終端機」，每次貼一行，等上一行完成再執行下一行：

```powershell
pymanager install 3.12
pymanager exec -V:3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

`.venv` 是這個實驗專用的 Python 環境。這些指令直接呼叫它，不必執行 Activate.ps1，也不用更改 PowerShell 的執行政策。

若已裝好 Python 3.12 且使用舊版 py 啟動器，可以用 `py -3.12 -m venv .venv` 建立環境，再執行上面最後兩行。

6. 打開 `AMR_Windows11.ipynb`，右上角 Select Kernel → Select Another Kernel → Python Environments → 選 `.venv`。
7. 若未出現 `.venv`，先關閉再開啟該資料夾，或用命令面板 Python: Select Interpreter 指向 `.venv\Scripts\python.exe`，再回筆記本選核心。
8. 逐格按 ▶，先執行第 1 格，看到「環境檢查通過」後再放影片。

## 2. 影片放置與命名

第 1 格會自動建立 `01_Raw_Videos` 等資料夾。

把影片放進 `01_Raw_Videos`，例如 `001_N01.mp4`、`001_E01.mp4`、`001_N01_up.mp4`。

格式為「三位以上受試者編號_完整情境代碼」。同一部影片含三次交接，原影片不加 T1／T2／T3。情境代碼在所有受試者間固定，與拍攝先後順序無關。

目前也接受 `001N01_up.mp4` 這類少一個分隔底線的檔名，並保留舊版 P01_C01 格式相容性。建議後續統一使用 `001_N01_up.mp4`；程式不會改名或移動原影片。同一情境若同時存在兩種寫法或不同格式副本，會要求先排除重複。

完整情境對照見 `condition_reference.csv`。E01=等速提前釋放，E02=等速錯過交接；N01／N02 分別保留給等速／減速正常版。這份表依提供的操作清單建立，並不代表已核對影片內容。N01、N02、E01～E06 的燈光狀態未提供，因此標記為待確認。

支援搜尋 MP4／MOV／AVI／MKV，大小寫皆可。保留原副檔名，不要用改名冒充轉檔。影片能否解碼仍取決於實際格式；原檔保持不動。請勿把不同格式但同一情境的兩份副本一起放入。

## 3. 筆記本操作順序

1. 環境檢查、建立資料夾。
2. 讀取影片清單、建立 `03_Trial_Annotations/trial_annotations.csv`。重跑會保留已填內容；新增影片時會追加列並備份原表。
3. 用 `SECOND` 指定想看的秒數，預覽對應影格。這裡沒有播放音訊，聲音提示請用音訊波形和原聲核對。
4. `RUN_ALL=False` 先處理 `TEST_VIDEO` 一部。確認後改成 `True` 再處理所有影片。
5. 在關鍵時刻預覽疊上關鍵點的畫面，檢查追蹤與左右手。`hand_index` 只是當格輸出順序，不能當成人的永久身分。
6. 用 Excel 填寫標記表，存成 **CSV UTF-8**，檔名與欄位名稱保持不變。participant 建議以文字格式保留 001；程式也會依 video 檔名補回 Excel 省略的前導零（只有數值相符時才補，不會把 002 改成 001）。存好並關閉 Excel，避免 Windows 鎖住檔案。
7. 執行 Trial 切分。只檢查本次選取的影片，所以先測試一部時，其他影片的時間可以先留白。

## 4. 時間怎麼填

| 欄位 | 意義 |
|---|---|
| start_s | 保留範圍起點，例如提示前 1 秒；請確認是有效等待期 |
| cue_s | 提示真的開始的時間；不是手開始移動的時間 |
| end_s | 保留範圍終點，例如交接完成後 0.5 秒，不超出影片或包含下一次 |
| hand | 要分析的 MediaPipe 左右手標籤：Left 或 Right，必須視覺核對 |
| hand_move_s | 選填，人工標記手開始持續移動的時間 |
| complete_s | 選填，依事先定義標記交接完成的時間 |
| cue_type | 提示種類，由研究者自行填寫 |
| notes | 遮擋、失敗交接或其他備註 |

一部影片三列，trial 填 1／2／3。每列必須 `0 ≤ start_s ≤ cue_s < end_s`，三段按時間順序、互不重疊。不要平均切成三段。

示範值（不是你的影片資料）：第一段 start_s=4、cue_s=5、end_s=9，表示保留 4 ≤ t < 9 秒。hand_move_s=5.38、complete_s=8.5 時，人工標記反應時間=0.38 秒，提示至完成=3.5 秒。

本程式使用解碼影格的 **presentation timestamp**，把第一個影格設為 0 秒，避免單純用 frame/FPS 估算可變影格率影片。請使用預覽顯示的時間核對。若音訊軟體的零點或外部裝置時鐘不同，需先對齊；不是自動完成多裝置同步。

如果預覽方向不對，在筆記本 `ROTATIONS` 填入該檔名與順時針 90／180／270 度。預覽與提取必須採相同設定。程式不會自動改左右鏡像。

無提示的情境，需要另定可比較的參考事件；不能任意填 cue_s。若失敗交接沒有完成事件，complete_s 留空並寫備註，不要偽造完成時間。

## 5. 輸出與研究用途

- `02_Landmarks_CSV/*_landmarks.csv`：每個偵測到的手／每個影格／21 點。x、y 是影像正規化座標；x_px、y_px 是像素；z 是相對手腕的模型深度，不是到相機的公尺距離。
- `*_frame_status.csv`：每個影格都有一列，即使沒偵測到手也會保存。不能把沒抓到當作沒有動。
- `*_metadata.json`：解碼時間基準、模型雜湊、套件版本與來源檔案資訊。只有完整成功才產生這個完成紀錄。第一次會連網下載官方模型。
- `Trials/時間編號/`：每個 Trial 的座標、frame-status 與本次使用的標記表。每次切分存新資料夾。
- `04_Trial_Features/trial_summary_時間編號.csv`：一列一個 Trial，包含人工標記的反應時間、提示至完成時間與指定手的偵測覆蓋率。

覆蓋率只表示該左右手標籤在多少影格中恰好出現一隻，不保證身分正確或座標準確。handedness_score 是左右手分類分數，不是每個關鍵點的準確度。

本入門版**不自動宣稱找到了提示、動作起始、真實 3D 速度或翻掌角度**。先保存原始資料與人工事件；自動起始門檻、平滑、遮擋處理、速度和路徑的正式方法，應在看過實際追蹤品質後決定。像素距離／速度不能直接當公尺／m/s。

同一受試者的 42 次交接是重複測量，不是 42 名獨立受試者。正式收資料前，固定套件版本與分析規則；完整跑通後可在終端機保存版本：

```powershell
.\.venv\Scripts\python.exe -m pip freeze > requirements-used.txt
```

## 6. 常見問題

| 畫面訊息 | 優先檢查 |
|---|---|
| 找不到 pymanager | 安裝的是 Python install manager 嗎？安裝後關閉再開 VS Code |
| 找不到 requirements.txt | VS Code 開啟的資料夾是否同時含 README、amr_tools.py、requirements.txt？ |
| No module named mediapipe | 筆記本核心是否選到本資料夾的 .venv？套件安裝是否成功？ |
| 無法下載模型 | 確認網路能連到 storage.googleapis.com；不需要把影片上傳 |
| CSV PermissionError | 先關閉 Excel 中開著的 CSV，再重跑 |
| 原影片已改變／舊結果不同 | 核對原檔與旋轉設定後，用 OVERWRITE=True 重跑提取 |
| 很多影格沒抓到手 | 檢查手的大小、模糊、遮擋與照明；先看疊點畫面 |

參考：
- https://developers.google.com/edge/mediapipe/solutions/setup_python
- https://developers.google.com/edge/mediapipe/solutions/vision/hand_landmarker?tab=Python
- https://docs.python.org/3/using/windows.html
- https://code.visualstudio.com/docs/datascience/jupyter-kernel-management
- https://pyav.org/docs/stable/api/frame.html

## 驗證範圍

已驗證筆記本格式與 Python 語法、實際可變影格率測試影片解碼，以及用模擬 0／1／2 手偵測輸出驗證 CSV、Trial 切分、漏抓保留、同標籤歧義覆蓋率、事件時間差、標記表檢查與疊點預覽。實際 MediaPipe 推論在此 Linux 測試環境受圖形函式庫限制，尚未完成；也尚未在 Windows 實機驗證。請先用一部實驗影片驗證安裝與辨識品質，再批次處理。

## 更新舊版的方法

關閉正在執行的筆記本，以本版同名 `amr_tools.py` 與 `AMR_Windows11.ipynb` 更新專案，並加入 `condition_reference.csv`。影片、既有 CSV、models 與 .venv 資料夾保留。重新啟動筆記本核心後從第 1 格執行；若先前未完成安裝，照上方安裝步驟即可。

命名更新已檢查：14 種代碼解析、截圖混用底線的格式、每人 42 列標記、001 前導零保存／還原、重複情境拒絕，以及 Trial 切分輸出的編號。
