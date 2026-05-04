<div align="center">

> 企業級多廠牌網路設備自動化備份工具  
> 透過 SSH 自動備份 Cisco、Fortinet、Juniper、HP/Aruba 設備組態，支援排程、自動清理與完整日誌記錄。

</div>

---

## 📋 目錄

- [✨ 功能特色](#-功能特色)
- [🖥️ 支援設備](#-支援設備)
- [🔧 環境需求](#-環境需求)
- [🚀 快速開始](#-快速開始)
- [📁 檔案結構](#-檔案結構)
- [⚙️ 設定說明](#-設定說明)
- [💻 使用方式](#-使用方式)
- [🗄️ 備份目錄結構](#-備份目錄結構)
- [🕐 排程設定](#-排程設定)
- [❓ 常見問題 FAQ](#-常見問題-faq)
- [🔒 安全性建議](#-安全性建議)
- [📝 更新日誌](#-更新日誌)

---

## ✨ 功能特色

| 功能                      | 說明                                                                    |
| ------------------------- | ----------------------------------------------------------------------- |
| 🏭 **多廠牌支援**         | Cisco IOS / NX-OS、Fortinet FortiGate、Juniper JunOS、HP/Aruba 統一備份 |
| ⏰ **自動排程**           | 內建每日定時備份（`--schedule` 模式），無須人工介入                     |
| 🗂️ **分類存放**           | 備份依廠牌自動建立子目錄，檔名含時間戳記方便追蹤                        |
| 🧹 **自動清理**           | 超過 `MAX_KEEP_DAYS` 天的舊備份自動刪除，節省磁碟空間                   |
| 📄 **完整日誌**           | 執行結果同步寫入 `.log` 檔與終端機，支援 UTF-8 中文與 Emoji             |
| 🛡️ **錯誤隔離**           | 單台設備連線失敗不影響其他設備，備份任務繼續執行                        |
| 🔌 **FortiGate 分頁處理** | 自動處理 `-- More --` 分頁輸出，並清除 ANSI 控制碼                      |
| 🔧 **易於擴充**           | 新增設備只需在 `DEVICES` 清單加入一筆 dict                              |

---

## 🖥️ 支援設備

| 廠牌           | 設備系列                     | `device_type`   | 備份指令                        |
| -------------- | ---------------------------- | --------------- | ------------------------------- |
| **Cisco**      | IOS / IOS-XE Switch & Router | `cisco_ios`     | `show running-config`           |
| **Cisco**      | NX-OS Nexus Switch           | `cisco_nxos`    | `show running-config`           |
| **Cisco**      | ASA 防火牆                   | `cisco_asa`     | `show running-config`           |
| **Fortinet**   | FortiGate 防火牆             | `fortinet`      | `show full-configuration`       |
| **Juniper**    | JunOS Switch & Router        | `juniper_junos` | `show configuration`            |
| **HP / Aruba** | ProCurve Switch              | `hp_procurve`   | `show running-config`           |
| **HP / H3C**   | Comware Switch               | `hp_comware`    | `display current-configuration` |
| **Aruba**      | Aruba OS                     | `aruba_os`      | `show running-config`           |

---

## 🔧 環境需求

| 項目            | 需求                                              |
| --------------- | ------------------------------------------------- |
| **作業系統**    | Windows 10+、macOS 10.15+、Linux（Ubuntu 20.04+） |
| **Python 版本** | Python **3.8** 以上                               |
| **網路需求**    | 管理主機可透過 SSH（Port 22）連線至所有目標設備   |
| **設備需求**    | 目標設備已啟用 SSH v2，並建立備份專用帳號         |

---

## 🚀 快速開始

### Step 1 — 複製專案

```bash
git clone https://github.com/0908908916/cisco_fortinet _auto_backed.git
cd cisco_fortinet _auto_backed
```

### Step 2 — 安裝依賴套件

```bash
pip install netmiko paramiko schedule
```

### Step 3 — 設定設備清單

開啟 `backup_all_vendors.py`，修改 `DEVICES` 清單填入你的設備資訊：

```python
DEVICES = [
    {
        "vendor":      "cisco",        # 廠牌（用於分類備份目錄）
        "device_type": "cisco_ios",    # 設備類型（參見支援設備表）
        "host":        "192.168.1.1",  # 設備管理 IP
        "username":    "admin",         # SSH 登入帳號
        "password":    "yourpassword",  # SSH 登入密碼
        "secret":      "enablepass",    # Enable 密碼（無則填 ""）
        "port":        22,              # SSH Port（預設 22）
        "name":        "core-sw-01",   # 裝置名稱（用於備份檔名）
    },
]
```

### Step 4 — 執行備份

```bash
python backup_all_vendors.py --now
```

---

## 📁 檔案結構

```
PyAuto_Switch/
│
├── backup_all_vendors.py    # ⭐ 統一多廠牌備份（推薦使用）
├── backup_cisco.py          # Cisco IOS / NX-OS 專用備份
├── backup_fortinet.py       # Fortinet FortiGate 專用備份（支援 VDOM & 分頁）
│
├── backups/                 # 備份根目錄（執行後自動建立）
│   ├── cisco/
│   ├── fortinet/
│   ├── juniper/
│   └── hp/
│
├── backup_all.log           # 統一備份執行日誌
├── backup_cisco.log         # Cisco 備份執行日誌
├── backup_fortinet.log      # Fortinet 備份執行日誌
│
└── README.md
```

---

## ⚙️ 設定說明

### 全域參數

在 `backup_all_vendors.py` 開頭可調整以下設定：

```python
BACKUP_ROOT     = "./backups"  # 備份根目錄路徑
BACKUP_SCHEDULE = "02:00"      # 每日排程執行時間（24 小時制 HH:MM）
MAX_KEEP_DAYS   = 30           # 備份保留天數（0 = 永不自動刪除）
```

### DEVICES 欄位說明

| 欄位          | 必填 | 說明                                                   |
| ------------- | :--: | ------------------------------------------------------ |
| `vendor`      |  ✅  | 廠牌名稱，用於建立備份子目錄（如 `cisco`、`fortinet`） |
| `device_type` |  ✅  | Netmiko 設備類型字串（參見支援設備表）                 |
| `host`        |  ✅  | 設備管理 IP 位址                                       |
| `username`    |  ✅  | SSH 登入帳號                                           |
| `password`    |  ✅  | SSH 登入密碼                                           |
| `secret`      |  ⬜  | Cisco Enable 密碼；不需要則填 `""`                     |
| `port`        |  ⬜  | SSH 連接埠，預設 `22`                                  |
| `name`        |  ⬜  | 自訂裝置名稱，用於備份檔名；未填則以 IP 代替           |

### Fortinet VDOM 設定（`backup_fortinet.py`）

```python
"vdom": "root"    # 無 VDOM 填 "root"；備份全域設定填 "global"
```

---

## 💻 使用方式

### 立即執行一次備份（全廠牌）

```bash
python backup_all_vendors.py --now

# 不帶引數效果相同
python backup_all_vendors.py
```

### 啟動每日定時排程

```bash
python backup_all_vendors.py --schedule
```

### 僅備份 Cisco 設備

```bash
python backup_cisco.py
```

### 僅備份 Fortinet 設備

```bash
python backup_fortinet.py
```

### 執行輸出範例

```
2025-05-01 02:00:01 [INFO] =======================================================
2025-05-01 02:00:01 [INFO]   備份任務開始 — 2025-05-01 02:00:01
2025-05-01 02:00:01 [INFO] =======================================================
2025-05-01 02:00:02 [INFO] [core-sw-01] 正在連線 (192.168.1.1)...
2025-05-01 02:00:05 [INFO] [core-sw-01] 執行: show running-config
2025-05-01 02:00:07 [INFO] [core-sw-01] ✅ 備份完成 → ./backups/cisco/core-sw-01_20250501_020007.cfg
2025-05-01 02:00:08 [INFO] [fg-01] 正在連線 (192.168.1.254)...
2025-05-01 02:00:13 [INFO] [fg-01] ✅ 備份完成 → ./backups/fortinet/fg-01_20250501_020013.cfg
2025-05-01 02:00:13 [INFO]
2025-05-01 02:00:13 [INFO]   結果 ✅ 成功: 2  ❌ 失敗: 0
```

---

## 🗄️ 備份目錄結構

備份檔案依廠牌自動分類儲存：

```
backups/
├── cisco/
│   ├── core-sw-01_20250501_020000.cfg
│   └── nexus-sw-01_20250501_020001.cfg
├── fortinet/
│   └── fg-01_20250501_020002.cfg
├── juniper/
│   └── juniper-sw-01_20250501_020003.cfg
└── hp/
    └── hp-sw-01_20250501_020004.cfg
```

**檔名格式：**

```
{裝置名稱}_{YYYYMMDD}_{HHMMSS}.cfg
```

備份檔案開頭會自動加入備份資訊標頭：

```
! Backup: core-sw-01 (192.168.1.1)
! Date  : 2025-05-01 02:00:07
! Type  : cisco_ios
!=============================================================

hostname core-sw-01
...（設備完整設定）
```

---

## 🕐 排程設定

### 方法一：內建排程模式（跨平台）

```bash
python backup_all_vendors.py --schedule
```

> ⚠️ 排程模式下終端機不可關閉，建議搭配 `screen`、`tmux` 或系統服務執行。

### 方法二：Linux / macOS Crontab

```bash
crontab -e
```

加入以下內容（每天凌晨 02:00 執行）：

```
0 2 * * * /usr/bin/python3 /opt/cisco_fortinet _auto_backed/backup_all_vendors.py --now >> /var/log/net_backup.log 2>&1
```

cisco_fortinet_auto_backed = 專案資料夾名稱

### 方法三：Windows 工作排程器

1. `Win + R` → 輸入 `taskschd.msc` 開啟工作排程器
2. 點選「建立基本工作」
3. 觸發程序選擇「每天」，設定執行時間
4. 動作設定如下：

| 欄位         | 填入內容                      |
| ------------ | ----------------------------- |
| 程式或指令碼 | `C:\Python311\python.exe`     |
| 加入引數     | `backup_all_vendors.py --now` |
| 開始位置     | 專案資料夾完整路徑            |

---

## ❓ 常見問題 FAQ

<details>
<summary><b>❌ 執行後出現「認證失敗」</b></summary>

**可能原因：**

- `username` 或 `password` 填寫錯誤
- Cisco 設備的 `secret`（enable 密碼）錯誤
- 設備 SSH ACL 禁止管理主機 IP 連線

**解決方式：**  
先手動測試 SSH 連線確認帳密正確：

```bash
ssh admin@192.168.1.1
```

</details>

<details>
<summary><b>❌ 執行後出現「連線逾時」</b></summary>

**可能原因：**

- 設備 IP 不可達
- 防火牆封鎖 Port 22
- 設備尚未啟用 SSH

**解決方式：**

```bash
# 測試網路連通性
ping 192.168.1.1

# 測試 SSH 連線
ssh admin@192.168.1.1

# Cisco 設備啟用 SSH（在設備上執行）
ip ssh version 2
```

</details>

<details>
<summary><b>⚠️ Log 檔案出現亂碼</b></summary>

**原因：** Windows 系統預設編碼為 CP950（Big5），與腳本的 UTF-8 中文及 Emoji 不相容。

**解決方式：** 本專案已在 `FileHandler` 加入 `encoding="utf-8"` 修正，請確認使用最新版腳本。  
開啟 log 檔時請使用支援 UTF-8 的編輯器，如 **VS Code** 或 **Notepad++**。

</details>

<details>
<summary><b>❌ 出現 ModuleNotFoundError</b></summary>

尚未安裝依賴套件，執行以下指令：

```bash
pip install netmiko paramiko schedule
```

若使用虛擬環境（venv），請確認已在正確環境下安裝。

</details>

<details>
<summary><b>⚠️ Fortinet 備份內容不完整</b></summary>

`backup_fortinet.py` 已內建 `-- More --` 分頁自動處理機制。  
若仍有問題，可在 FortiGate 上執行以下指令停用分頁：

```
config system console
set output standard
end
```

</details>

<details>
<summary><b>⚠️ Cisco 備份沒有取得完整設定</b></summary>

Cisco IOS 設備登入後預設在一般使用者模式（User EXEC Mode），無法執行 `show running-config`。  
請確認 `DEVICES` 中的 `secret` 欄位填入正確的 enable 密碼。

</details>

---

## 🔒 安全性建議

### ① 使用 `.env` 管理密碼（強烈建議）

避免密碼明文存放在腳本中，改用環境變數管理：

```bash
pip install python-dotenv
```

建立 `.env` 檔案（**請加入 `.gitignore` 不要 commit！**）：

```env
CISCO_PASSWORD=yourpassword
CISCO_SECRET=yourenable
FG_PASSWORD=yourpassword
```

腳本中讀取方式：

```python
from dotenv import load_dotenv
import os

load_dotenv()
password = os.getenv("CISCO_PASSWORD")
```

### ② 建立專用備份帳號

在設備上建立唯讀的備份專用帳號，避免使用最高權限帳號執行備份，降低資安風險。

### ③ 保護備份檔案

- 備份目錄設定適當存取權限，限制非授權人員讀取
- 備份檔案包含設備完整設定，屬於高度敏感資料
- 定期將備份複製至異地或離線儲存媒體

---

## 📝 更新日誌

| 版本     | 日期       | 內容                                              |
| -------- | ---------- | ------------------------------------------------- |
| `v1.0.0` | 2025-05-01 | 🎉 初始版本發布                                   |
|          |            | 支援 Cisco IOS/NX-OS、Fortinet、Juniper、HP/Aruba |
|          |            | 內建排程、自動清理、完整中文日誌                  |
|          |            | 修正 Windows log 檔亂碼問題（UTF-8 編碼）         |

---

<div align="center">

**Made with ❤️ for Network Engineers**

</div>
