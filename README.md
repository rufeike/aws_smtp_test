# AWS SES / SMTP 帳號管理與郵件發送測試平台

一套基於 Python（`FastAPI` + `smtplib` + `SQLite`）開發的輕量級 Web 管理與測試工具，專為集中管理多組 **AWS SES（Simple Email Service）** 及各類標準 **SMTP**（如 Gmail、QQ 郵箱、163 郵箱、企業郵件伺服器）帳號、檢測連線握手與測試郵件發送而設計。

---

## 核心特色

- **管理員登入保護**：全站頁面與後端 API 皆受 `HttpOnly` 簽章 Session 保護；無硬編碼預設密碼，首次啟動自動引導建立管理員帳密（密碼以 `PBKDF2-HMAC-SHA256` 20 萬次迭代雜湊儲存）。
- **多組 SMTP 帳號管理**：支援新增、編輯、複製、刪除多組帳號，前端自動遮罩密碼顯示，編輯時留空密碼即可保留原設定。
- **AWS SES 全區域中文快速帶入**：內建 24 個 AWS SES 區域中英文對照選單，一鍵帶入對應的 `email-smtp.<region>.amazonaws.com` 主機位址與常用埠號（`587 STARTTLS`、`465 SSL/TLS`、`2587`、`2465`）。
- **免寄信一鍵連線測試**：無需實際寄出信件，即可快速驗證 TCP 連線、TLS/STARTTLS 握手與 SMTP `AUTH` 認證是否正常，並顯示連線耗時。
- **完整測試發信功能**：
  - 支援 **多人收件**（`To` / `Cc` / `Bcc` 逗號或分號分隔）、`Reply-To`、**多檔案附件上傳**。
  - 支援 **HTML 富文本（含即時預覽）**、純文字、雙格式（Multipart），並提供一鍵帶入診斷測試信範本。
  - 支援臨時覆寫 `From Email`，方便測試同一組 AWS IAM SMTP 憑證下不同的已驗證網域（Verified Identity）。
  - 支援 AWS SES 進階追蹤標頭：`X-SES-CONFIGURATION-SET` 與 `X-SES-MESSAGE-TAGS`。
- **底層 SMTP 協定日誌與智能排錯**：完整擷取 SMTP 握手互動過程（自動遮罩 Base64 認證敏感資料）、提取 AWS SES `Message ID`，並針對常見錯誤（如 `535`、`554 Sandbox`、埠號協定不符等）自動提供中文排錯建議。
- **發送歷史記錄**：本地留存每次發送測試的狀態、耗時、Message ID 與完整協定日誌，方便回溯比對。

---

## 環境需求與快速啟動

### 1. 環境需求
- Python `3.9` 或以上版本（推薦 Python `3.10+`）

### 2. 安裝依賴套件
在專案根目錄執行：

```bash
pip install -r requirements.txt
```

### 3. 啟動服務

```bash
python run.py
```

常用啟動參數：
```bash
# 指定監聽所有網卡與自訂埠號（例如部署於內網測試機）
python run.py --host 0.0.0.0 --port 8080

# 開發模式（修改程式碼自動重載）
python run.py --reload
```

啟動後開啟瀏覽器訪問：**http://127.0.0.1:8000**

---

## 系統使用教學

### 第一步：首次啟用與管理員登入 (`/login`)

1. **首次開啟網頁**：當本地資料庫尚無任何管理員時，系統會自動顯示「**首次啟用：建立管理員帳號**」頁面。
2. 輸入您自訂的管理員帳號（預設填入 `admin`，可自由修改）與至少 6 位數密碼，點擊「**建立管理員並登入系統**」。
   - *註：建立完成後，初始化介面即永久關閉，後續訪問皆需透過該帳密登入。*
3. **修改密碼與登出**：登入後可隨時點擊畫面右上角的「**修改密碼**」更新密碼（更新後其他瀏覽器或舊裝置上的登入狀態會立即自動失效），或點擊「**登出**」離開系統。
4. **（選填）透過環境變數預設管理員**：若於自動化部署環境使用，可複製 `.env.example` 為 `.env`，填入 `ADMIN_USERNAME` 與 `ADMIN_PASSWORD`，系統首次啟動時會自動建立該管理員。

---

### 第二步：新增與管理 SMTP 帳號 (`/accounts`)

點擊右上角「**+ 新增 SMTP 帳號**」開啟設定視窗：

#### A. 配置 AWS SES SMTP 帳號
1. **帳號別名**：輸入好辨識的名稱（如：`AWS 東京正式環境`、`美東測試機`）。
2. **AWS SES 區域快速帶入**：選擇您開通 SES 的區域（例如 `ap-northeast-1 — 亞太地區（東京）`），系統會自動填入對應的 SMTP 主機位址。
3. **加密方式與連接埠**：點擊快速切換按鈕，推薦使用 **`587 (STARTTLS)`** 或 **`465 (SSL/TLS)`**（若雲端環境限制標準埠號，也可改選 `2587` 或 `2465`）。
4. **SMTP 使用者名稱與密碼**：
   - 請填入 AWS SES 控制台 **「SMTP settings -> Create SMTP credentials」** 產生的專用 SMTP 帳號與密碼。
   - ⚠️ **注意**：AWS SES 的 SMTP 密碼與一般 IAM 的 `Secret Access Key` 不同，直接填寫 IAM Secret Key 會出現 `535 Authentication Credentials Invalid` 錯誤。
5. **預設寄件者信箱 (`From Email`)**：填入已在該 AWS SES 區域完成驗證（Verified Identity）的網域信箱或單一信箱。
6. 點擊左下角「**測試連線與認證**」確認連線綠燈後，點擊「**儲存帳號**」。

#### B. 配置其他常見郵箱（Gmail / QQ / 163）
在「AWS SES 區域快速帶入」選擇 **`-- 自訂 SMTP 主機 --`**，並依下表填寫（`Configuration Set` 請留空）：

| 郵箱服務 | SMTP 主機 (`Host`) | 推薦加密與埠號 (`Port`) | 使用者名稱 (`Username`) | 密碼 (`Password`) 填寫說明 |
| :--- | :--- | :--- | :--- | :--- |
| **Gmail (Google)** | `smtp.gmail.com` | `STARTTLS` : `587`<br>*(或 `SSL/TLS` : `465`)* | 完整 Gmail 信箱 | 需開啟 Google 兩步驟驗證並產生 **應用程式密碼 (App Password)** |
| **QQ 郵箱** | `smtp.qq.com` | `SSL/TLS` : `465`<br>*(或 `STARTTLS` : `587`)* | 完整 QQ 信箱 | 需填寫 QQ 郵箱設定中開啟 SMTP 後產生的 **16 位授權碼** |
| **163 郵箱** | `smtp.163.com` | `SSL/TLS` : `465` | 完整 163 信箱 | 需填寫 163 郵箱開啟 POP3/SMTP 後設定的 **客戶端授權密碼** |

> **提示**：使用 Gmail / QQ / 163 時，「**預設寄件者信箱 (`From Email`)**」必須與「**使用者名稱 (`Username`)**」完全一致，否則郵件伺服器會拒絕發送。

---

### 第三步：測試郵件發送 (`/send`)

在帳號卡片點擊「**去發測試信**」或切換至頂部「**測試郵件發送**」分頁：

1. **選擇發信帳號與寄件者**：
   - 選擇帳號後會自動帶入預設寄件者信箱與顯示名稱。
   - 若您已在 AWS SES 驗證整個網域（如 `@yourdomain.com`），可直接在此臨時修改 `From Email`（如改為 `billing@yourdomain.com`）測試不同寄件身分。
2. **填寫收件者（支援多人收件）**：
   - 在 `收件者信箱 (To)` 輸入目標信箱；若要同時寄給多人，請用 **逗號 `,`** 或 **分號 `;`** 分隔（例如：`a@example.com, b@example.com`）。
   - ⚠️ **AWS SES 沙盒模式提醒**：若您的 AWS SES 尚處於 **Sandbox（沙盒模式）**，除了寄件者之外，**所有收件者信箱**也必須先在 AWS SES 後台完成驗證才能收信；移出 Sandbox（Production Access）後即可寄給任意外部信箱。
3. **進階選項（選填，預設可摺疊留空）**：
   - **副本 (`Cc`) / 密件副本 (`Bcc`)**：同樣支援以逗號或分號分隔多個信箱。
   - **回覆信箱 (`Reply-To`)**：指定收件人點擊「回覆」時的收信位址。
   - **`X-SES-CONFIGURATION-SET`**：若您在 AWS SES 建立過 Configuration Set（用於追蹤退信 Bounce、投訴 Complaint、開信率並推送至 SNS / CloudWatch），可填入名稱進行事件觸發測試；**未建立過請務必留空**。
   - **`X-SES-MESSAGE-TAGS`**：搭配 Configuration Set 使用的自訂分類標籤（格式如 `env=staging,type=test`）。
4. **內容格式、範本與附件**：
   - 點擊右上角「**AWS 診斷 HTML 範本**」或「**純文字範本**」可一鍵產生包含當前帳號資訊與時間戳記的測試信。
   - 使用 HTML 模式時，可點擊「**預覽 HTML 效果**」即時檢視排版。
   - 可於「**附件檔案**」選取一個或多個本地檔案測試 MIME 附件發送。
5. **檢視發送結果與協定日誌**：
   - 點擊「**立即發送測試郵件**」後，右側面板會即時顯示：
     - 發送狀態、總耗時（`ms`）與 AWS SES 回傳的 **`Message ID`**。
     - 若發送失敗，自動顯示針對該錯誤代碼的 **AWS SES 排錯建議**。
     - 下方終端機視窗顯示完整的 **SMTP 協定握手紀錄**（可一鍵複製提供給維運或客服排查，密碼欄位已自動遮罩為 `[MASKED_CREDENTIALS]`）。

---

### 第四步：查看發送歷史記錄 (`/logs`)

切換至「**發送歷史記錄**」分頁：
- 可檢視過往測試的時間、成功/失敗狀態、使用帳號、寄件者與收件者、主旨、耗時與 `SES Message ID`。
- 點擊任一筆紀錄右側的「**詳情 / 日誌**」，即可再次調閱當時完整的錯誤診斷與 SMTP 協定互動紀錄。
- 點擊右上角「**清空記錄**」可一鍵清除歷史測試日誌。

---

## 專案目錄結構與資料安全

```text
aws_smtp_test/
├── app/
│   ├── auth.py            # 管理員密碼 PBKDF2 雜湊與 HMAC Session 簽章驗證
│   ├── database.py        # SQLite 資料表初始化與 CRUD 操作
│   ├── main.py            # FastAPI 頁面路由、登入保護與 API 端點
│   ├── smtp_service.py    # AWS SES 區域清單、SMTP 連線發信、日誌遮罩與錯誤診斷
│   ├── static/
│   │   ├── app.js         # 前端互動邏輯
│   │   └── style.css      # 介面樣式表
│   └── templates/
│       ├── index.html     # 主管理與測試發信介面
│       └── login.html     # 登入與首次啟用管理員設定頁面
├── data/                  # [已被 .gitignore 排除] 自動產生之本地 SQLite 資料庫與 Session 金鑰
├── tests/
│   └── test_app.py        # 自動化端對端測試（含模擬 SMTP 伺服器與登入權限測試）
├── .env.example           # 環境變數設定範本
├── .gitignore             # Git 忽略清單（防止資料庫與帳密外洩）
├── requirements.txt       # Python 依賴套件清單
├── README.md              # 系統使用說明文件
└── run.py                 # 伺服器啟動入口腳本
```

### 隱私與 GitHub 同步安全說明
- 所有管理員密碼雜湊、Session 簽章金鑰（`data/.session_secret`）、您新增的 SMTP 帳號密碼與歷史發信紀錄，皆集中存放於本地 `data/smtp_manager.db` 目錄下。
- `.gitignore` 已預設排除 `data/`、`*.db`、`.env`、`*credentials*` 等所有敏感路徑，確保將程式碼推送至 GitHub 時不會洩漏任何私人憑證或郵件紀錄。
- **注意**：若忘記管理員登入密碼，可停止服務後刪除本地 `data/smtp_manager.db`（或使用 SQLite 工具清空 `users` 資料表），重新啟動即可再次進入首次設定畫面。

---

## 執行自動化測試

專案內建模擬 AWS SES SMTP 伺服器的端對端測試（測試過程使用獨立暫存資料庫，不會影響您正式的 `data/smtp_manager.db`）：

```bash
python -m pytest -v
```
