#!/usr/bin/env python3
"""
╔══════════════════════════════════════════════════════════════╗
║          Cisco 設備自動化備份腳本                            ║
║  支援裝置: Cisco IOS / IOS-XE / NX-OS                       ║
║  連線方式: SSH（透過 Netmiko 函式庫）                        ║
║  安裝依賴: pip install netmiko                               ║
╚══════════════════════════════════════════════════════════════╝

使用方式:
    python backup_cisco.py

備份結果:
    - 備份檔案儲存於 BACKUP_DIR 指定目錄
    - 執行日誌同步寫入 backup_cisco.log 及終端機
"""

# ── 標準函式庫 ────────────────────────────────────────────────
import os                      # 處理目錄建立、路徑組合等檔案系統操作
import logging                 # 記錄執行日誌（INFO / ERROR 等等級）
from datetime import datetime  # 取得當前時間，用於產生備份檔名時間戳記

# ── 第三方函式庫 ──────────────────────────────────────────────
# Netmiko：專為網路設備設計的 SSH 連線函式庫
#   ConnectHandler             → 建立 SSH 連線的主要類別
#   NetmikoTimeoutException    → 連線逾時時拋出的例外
#   NetmikoAuthenticationException → 帳號或密碼錯誤時拋出的例外
from netmiko import ConnectHandler, NetmikoTimeoutException, NetmikoAuthenticationException


# ══════════════════════════════════════════════════════════════
#  ▼▼▼  設定區：請依實際環境修改以下內容  ▼▼▼
# ══════════════════════════════════════════════════════════════

# 備份檔案儲存目錄（若不存在會自動建立）
BACKUP_DIR = "./backups/cisco"

# 要備份的設備清單，每個 dict 代表一台設備
# 欄位說明：
#   device_type → Netmiko 設備類型字串，決定登入行為與指令相容性
#   host        → 設備管理 IP 位址
#   username    → SSH 登入帳號
#   password    → SSH 登入密碼
#   secret      → Cisco enable 密碼（進入特權模式用），無則填 ""
#   port        → SSH 連接埠（預設 22）
DEVICES = [
    {
        "device_type": "cisco_ios",   # Cisco IOS / IOS-XE 裝置類型
        "host": "192.168.1.1",        # 設備管理 IP
        "username": "admin",          # SSH 登入帳號
        "password": "yourpassword",   # SSH 登入密碼
        "secret": "yourenable",       # Enable 密碼（若不需要可留空字串 ""）
        "port": 22,                   # SSH Port（預設 22）
    },
    {
        "device_type": "cisco_nxos",  # Cisco Nexus NX-OS 裝置類型
        "host": "192.168.1.2",
        "username": "admin",
        "password": "yourpassword",
        "secret": "",                 # NX-OS 通常不需要 enable 密碼，留空即可
        "port": 22,
    },
]

# ══════════════════════════════════════════════════════════════


# ── 日誌設定 ──────────────────────────────────────────────────
# 同時輸出到：
#   1. backup_cisco.log 檔案（方便日後查閱歷史記錄）
#   2. 終端機畫面（方便即時監控執行狀況）
logging.basicConfig(
    level=logging.INFO,                           # 記錄 INFO 等級以上的訊息
    format="%(asctime)s [%(levelname)s] %(message)s",  # 格式：時間 [等級] 訊息
    handlers=[
        logging.FileHandler("backup_cisco.log", encoding="utf-8"),  # 將日誌寫入檔案
        logging.StreamHandler(),                  # 同步輸出至終端機
    ],
)
# 取得此模組專屬的 logger 實例（以模組名稱區分不同來源的日誌）
log = logging.getLogger(__name__)


def backup_device(device: dict) -> bool:
    """
    對單一 Cisco 設備執行備份。

    流程：
        1. 建立備份目錄與檔案路徑
        2. 透過 SSH 連線至設備
        3. 若有設定 secret，進入 enable 特權模式
        4. 執行 show running-config 取得完整設定
        5. 將設定內容寫入備份檔案
        6. 中斷 SSH 連線

    參數:
        device (dict): 設備連線資訊（參見 DEVICES 清單格式）

    回傳:
        bool: 備份成功回傳 True，失敗回傳 False
    """
    # 取出設備 IP，用於日誌顯示與檔名
    host = device["host"]

    # 產生含日期時間的時間戳記，格式範例：20250501_143025
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    # 確保備份目錄存在（exist_ok=True 表示目錄已存在時不報錯，不會拋出例外）
    os.makedirs(BACKUP_DIR, exist_ok=True)

    # 組合備份檔案的完整路徑，範例：./backups/cisco/192.168.1.1_20250501_143025.txt
    filepath = os.path.join(BACKUP_DIR, f"{host}_{timestamp}.txt")

    try:
        log.info(f"[{host}] 正在連線...")

        # 建立 SSH 連線至設備
        # **{...} 是 Python 的字典解包語法，將 dict 展開為關鍵字引數傳入 ConnectHandler
        # 此處過濾掉自訂的 "secret" 鍵，因為 ConnectHandler 的 secret 引數需另外處理
        conn = ConnectHandler(
            **{k: v for k, v in device.items() if k != "secret"})

        # 若設定了 enable 密碼，則切換至特權模式（Privileged EXEC Mode）
        # Cisco IOS 設備預設登入為一般使用者模式（User EXEC Mode），
        # 需要輸入 enable 指令並提供密碼才能執行 show running-config
        if device.get("secret"):
            conn.enable()

        log.info(f"[{host}] 取得設定中...")

        # 執行 show running-config 指令，取得設備當前執行中的完整設定（Running Config）
        # 此指令輸出包含介面設定、路由協定、ACL、VLAN 等所有設定
        output = conn.send_command("show running-config")

        # 備份完成後立即中斷 SSH 連線，釋放設備端的連線資源
        conn.disconnect()

        # 將備份內容寫入本地檔案（UTF-8 編碼以確保特殊字元不亂碼）
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(output)

        log.info(f"[{host}] ✅ 備份完成 → {filepath}")
        return True  # 備份成功，回傳 True

    except NetmikoAuthenticationException:
        # SSH 認證失敗：帳號錯誤、密碼錯誤，或設備的 SSH ACL 禁止此來源 IP 連線
        log.error(f"[{host}] ❌ 認證失敗，請確認帳號密碼")

    except NetmikoTimeoutException:
        # SSH 連線等待逾時：可能原因為 IP 不可達、設備當機、防火牆封鎖 Port 22
        log.error(f"[{host}] ❌ 連線逾時，請確認 IP 與網路")

    except Exception as e:
        # 捕捉其他未預期的錯誤，例如：
        #   - 設備在傳輸過程中重啟
        #   - SSH 協定版本不相容
        #   - 磁碟空間不足導致寫入失敗
        log.error(f"[{host}] ❌ 發生錯誤: {e}")

    return False  # 任何例外皆回傳 False，表示此設備備份失敗


def main():
    """
    主程式入口：
        依序備份 DEVICES 清單中的所有設備，
        最後統計並顯示成功與失敗數量。
    """
    # 輸出任務開始的分隔線，方便在日誌中區分每次執行的記錄
    log.info("=" * 50)
    log.info("Cisco 備份任務開始")
    log.info("=" * 50)

    # 初始化計數器字典，用於統計本次執行的結果
    results = {"success": 0, "fail": 0}

    # 逐一對 DEVICES 清單中的每台設備執行備份
    for device in DEVICES:
        ok = backup_device(device)
        # 三元運算子：備份成功（ok=True）則累加 success 計數，否則累加 fail 計數
        results["success" if ok else "fail"] += 1

    # 輸出本次備份的最終統計結果
    log.info(f"\n備份結束 ✅ 成功: {results['success']}  ❌ 失敗: {results['fail']}")


# ── 程式進入點 ────────────────────────────────────────────────
# Python 慣例：當此腳本被直接執行時（非被其他模組 import 使用），
# __name__ 的值為 "__main__"，才會呼叫 main() 函式
if __name__ == "__main__":
    main()
