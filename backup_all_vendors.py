#!/usr/bin/env python3
"""
╔══════════════════════════════════════════════════════════════╗
║      多廠牌 Switch / Router / Firewall 統一自動備份腳本      ║
║  支援廠牌: Cisco IOS/IOS-XE/NX-OS、Juniper、HP/Aruba、      ║
║            Fortinet FortiGate                                ║
║  連線方式: SSH（透過 Netmiko 函式庫）                        ║
║  安裝依賴: pip install netmiko schedule paramiko             ║
╚══════════════════════════════════════════════════════════════╝

使用方式:
    python backup_all_vendors.py           # 立即執行一次備份
    python backup_all_vendors.py --now     # 立即執行一次備份（明確指定）
    python backup_all_vendors.py --schedule  # 啟動每日排程模式

備份結果:
    - 備份檔案依廠牌分類存放於 BACKUP_ROOT/<vendor>/ 目錄下
    - 檔名格式：{裝置名稱}_{YYYYMMDD_HHMMSS}.cfg
    - 執行日誌同步寫入 backup_all.log 及終端機
    - 超過 MAX_KEEP_DAYS 天的舊備份會自動刪除
"""

# ── 標準函式庫 ────────────────────────────────────────────────
import os       # 檔案系統操作（目錄建立、路徑組合、檔案列舉）
import re       # 正規表示式，用於清除終端機 ANSI 控制碼
import logging  # 執行日誌記錄
import time     # 提供 sleep()，以及取得檔案修改時間（用於舊備份清理）
from datetime import datetime  # 取得當前時間，產生時間戳記

# ── 第三方函式庫 ──────────────────────────────────────────────
# schedule：輕量化 Python 排程函式庫，使用 cron-like 語法設定定時任務
import schedule

# Netmiko：支援多廠牌網路設備的 SSH 函式庫（基於 Paramiko）
#   ConnectHandler             → 建立 SSH 連線的主要類別，自動處理各廠牌的登入差異
#   NetmikoTimeoutException    → SSH 連線逾時時拋出的例外
#   NetmikoAuthenticationException → SSH 認證失敗時拋出的例外
from netmiko import ConnectHandler, NetmikoTimeoutException, NetmikoAuthenticationException


# ══════════════════════════════════════════════════════════════
#  ▼▼▼  設定區：請依實際環境修改以下內容  ▼▼▼
# ══════════════════════════════════════════════════════════════

# 備份根目錄，各廠牌的備份會存放於此目錄下的子目錄
# 範例結構：./backups/cisco/、./backups/fortinet/、./backups/juniper/
BACKUP_ROOT = "./backups"

# 排程執行時間（24 小時制，HH:MM 格式）
# 僅在 --schedule 模式下有效；建議設在凌晨低峰時段，減少對設備的影響
BACKUP_SCHEDULE = "02:00"

# 備份保留天數：超過此天數的舊備份檔案將被自動刪除
# 設為 0 表示永不自動刪除，需手動管理磁碟空間
MAX_KEEP_DAYS = 30

# ── 設備清單 ──────────────────────────────────────────────────
# 每個 dict 代表一台設備，欄位說明：
#   vendor      → 廠牌名稱（自訂，用於建立備份子目錄）
#   device_type → Netmiko 設備類型（決定 SSH 登入流程與指令相容性）
#   host        → 設備管理 IP 位址
#   username    → SSH 登入帳號
#   password    → SSH 登入密碼
#   secret      → Cisco enable 密碼（其他廠牌留空 ""）
#   port        → SSH 連接埠（預設 22）
#   name        → 裝置自訂名稱（用於備份檔名，建議用英數字與 - _）
DEVICES = [
    # ── Cisco IOS / IOS-XE 系列 ──────────────────────────────
    # 適用於 Catalyst 系列交換器、ISR/ASR 路由器等
    {
        "vendor": "cisco",
        "device_type": "cisco_ios",
        "host": "192.168.1.1",
        "username": "admin",
        "password": "pass1234",
        "secret": "enable1234",  # Cisco IOS 需要 enable 密碼進入特權模式
        "port": 22,
        "name": "core-sw-01",   # 自訂名稱（用於備份檔名）
    },
    # ── Cisco NX-OS 系列 ─────────────────────────────────────
    # 適用於 Nexus 資料中心交換器
    {
        "vendor": "cisco",
        "device_type": "cisco_nxos",
        "host": "192.168.1.2",
        "username": "admin",
        "password": "pass1234",
        "secret": "",            # NX-OS 通常不需要 enable 密碼
        "port": 22,
        "name": "nexus-sw-01",
    },
    # ── Juniper JunOS 系列 ───────────────────────────────────
    # 適用於 EX 系列交換器、MX/QFX 系列路由器
    {
        "vendor": "juniper",
        "device_type": "juniper_junos",
        "host": "192.168.1.10",
        "username": "admin",
        "password": "pass1234",
        "secret": "",            # JunOS 不使用 enable 機制
        "port": 22,
        "name": "juniper-sw-01",
    },
    # ── HP ProCurve / Aruba 系列 ─────────────────────────────
    # 適用於 HP ProCurve 及 Aruba CX/2930 等交換器
    {
        "vendor": "hp",
        "device_type": "hp_procurve",
        "host": "192.168.1.20",
        "username": "manager",   # HP ProCurve 預設管理員帳號為 manager
        "password": "pass1234",
        "secret": "",
        "port": 22,
        "name": "hp-sw-01",
    },
    # ── Fortinet FortiGate 系列 ──────────────────────────────
    # 適用於 FortiGate 防火牆（使用 Netmiko 的 fortinet 驅動程式）
    {
        "vendor": "fortinet",
        "device_type": "fortinet",
        "host": "192.168.1.254",
        "username": "admin",
        "password": "pass1234",
        "secret": "",
        "port": 22,
        "name": "fg-01",
    },
]

# ══════════════════════════════════════════════════════════════


# ── 各廠牌對應的備份指令映射表 ───────────────────────────────
# key   → Netmiko 的 device_type 字串
# value → 取得設備完整設定所使用的 CLI 指令
# 若設備類型不在此映射表中，預設使用 "show running-config"
BACKUP_COMMANDS = {
    "cisco_ios":     "show running-config",           # Cisco IOS / IOS-XE
    "cisco_ios_xe":  "show running-config",           # Cisco IOS-XE（部分版本需明確區分）
    "cisco_nxos":    "show running-config",           # Cisco Nexus NX-OS
    "cisco_asa":     "show running-config",           # Cisco ASA 防火牆
    "juniper_junos": "show configuration",            # Juniper JunOS
    "hp_procurve":   "show running-config",           # HP ProCurve / Aruba
    "hp_comware":    "display current-configuration",  # HP Comware / H3C
    "fortinet":      "show full-configuration",       # Fortinet FortiGate（完整設定）
    "aruba_os":      "show running-config",           # Aruba OS
}


# ── 日誌設定 ──────────────────────────────────────────────────
# 同時寫入日誌檔案與終端機
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler("backup_all.log", encoding="utf-8"),  # 寫入日誌檔案
        logging.StreamHandler(),                # 輸出至終端機
    ],
)
log = logging.getLogger(__name__)


def clean_ansi(text: str) -> str:
    """
    移除字串中的 ANSI escape codes（終端機控制碼）。

    某些設備的 SSH 回應夾雜顏色、游標移動等控制碼，
    這些字元不屬於設定內容，必須清除才能得到乾淨的設定文字。

    常見的 ANSI codes 範例：
        \x1b[32m → 設定文字顏色為綠色
        \x1b[0m  → 重設顏色
        \x1b[K   → 清除游標至行尾
        \r       → 回車符（部分設備的換行為 \r\n）

    參數:
        text (str): 含有 ANSI 控制碼的原始文字

    回傳:
        str: 清除控制碼後的純文字
    """
    # 正規表示式說明：
    #   \x1b        → ESC 字元（ASCII 27，ANSI code 的起始符號）
    #   \[          → 左中括號（ANSI CSI 序列的固定格式）
    #   [0-9;]*     → 零個或多個數字或分號（序列參數部分）
    #   [mKH]       → 序列終止字元（m=顏色, K=清行, H=游標移動）
    #   |           → 或
    #   \r          → 回車符
    return re.sub(r"\x1b\[[0-9;]*[mKH]|\r", "", text)


def purge_old_backups(directory: str, days: int):
    """
    刪除指定目錄中超過保留天數的舊備份檔案。

    每次備份成功後會呼叫此函式，維持備份目錄的磁碟使用量在合理範圍內。

    參數:
        directory (str): 要清理的備份目錄路徑
        days      (int): 保留天數，超過此天數的檔案將被刪除；
                         設為 0 或負數時不執行任何清理
    """
    # 若 days <= 0 或目錄不存在，直接返回不做任何動作
    if days <= 0 or not os.path.isdir(directory):
        return

    # 計算截止時間（Unix timestamp）
    # time.time() 回傳目前時間的 timestamp（秒）
    # 86400 = 24 * 60 * 60（一天的秒數）
    now = time.time()
    cutoff = now - days * 86400  # 早於此 timestamp 的檔案視為過期

    # 逐一檢查目錄中的每個檔案
    for fname in os.listdir(directory):
        fpath = os.path.join(directory, fname)

        # 只處理一般檔案（跳過子目錄）
        # os.path.getmtime() 回傳檔案最後修改時間的 timestamp
        if os.path.isfile(fpath) and os.path.getmtime(fpath) < cutoff:
            os.remove(fpath)
            log.info(f"[清理] 已刪除舊備份: {fpath}")


def backup_device(device: dict) -> bool:
    """
    對單一設備執行備份作業。

    流程：
        1. 從 device dict 提取基本資訊，建立備份目錄與檔案路徑
        2. 查詢此 device_type 對應的備份指令
        3. 過濾出 Netmiko 需要的連線參數
        4. 建立 SSH 連線，若有 secret 則進入 enable 模式
        5. 執行備份指令，取得設定文字
        6. 清除 ANSI 控制碼，加入備份標頭後寫入檔案
        7. 執行舊備份清理
        8. 中斷 SSH 連線

    參數:
        device (dict): 設備連線資訊（參見 DEVICES 清單格式）

    回傳:
        bool: 備份成功回傳 True，任何失敗回傳 False
    """
    # 取出常用欄位，若 name 未設定則以 IP 作為備用名稱
    host = device["host"]
    name = device.get("name", host)      # 裝置名稱（用於日誌與檔名）
    vendor = device.get("vendor", "unknown")  # 廠牌（用於建立備份子目錄）
    device_type = device["device_type"]  # Netmiko 設備類型字串

    # 產生時間戳記，格式：YYYYMMDD_HHMMSS，例如 20250501_020000
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    # 備份目錄：BACKUP_ROOT/<vendor>/，例如 ./backups/cisco/
    backup_dir = os.path.join(BACKUP_ROOT, vendor)
    os.makedirs(backup_dir, exist_ok=True)  # 若目錄不存在則建立

    # 備份檔案路徑，例如：./backups/cisco/core-sw-01_20250501_020000.cfg
    filepath = os.path.join(backup_dir, f"{name}_{timestamp}.cfg")

    # 從映射表取得此設備類型對應的備份指令
    # 若找不到對應的指令，預設使用 "show running-config"（適用多數 Cisco 設備）
    cmd = BACKUP_COMMANDS.get(device_type, "show running-config")

    # ── 過濾 Netmiko 連線參數 ──────────────────────────────────
    # DEVICES 中包含自訂欄位（如 vendor、name），這些欄位不能傳給 ConnectHandler
    # 只保留 Netmiko 支援的標準連線參數
    netmiko_keys = {
        "device_type",    # 設備類型（必填）
        "host",           # IP 位址（必填）
        "username",       # 登入帳號（必填）
        "password",       # 登入密碼（必填）
        "secret",         # Enable 密碼（可選）
        "port",           # SSH Port（可選，預設 22）
        "timeout",        # 連線逾時秒數（可選）
        "session_timeout",  # Session 逾時秒數（可選）
        "auth_timeout",   # 認證逾時秒數（可選）
    }
    # 使用字典推導式，只保留 Netmiko 接受的參數
    conn_params = {k: v for k, v in device.items() if k in netmiko_keys}

    try:
        log.info(f"[{name}] 正在連線 ({host})...")

        # 建立 SSH 連線
        # ConnectHandler 會根據 device_type 自動選擇對應的登入流程
        # 例如：Cisco IOS 會自動處理 "Password:" 提示、Juniper 處理 "---" 確認等
        conn = ConnectHandler(**conn_params)

        # 若設定了 enable 密碼，切換至特權模式
        # 主要用於 Cisco IOS/IOS-XE，其他廠牌通常不需要
        if device.get("secret"):
            conn.enable()

        log.info(f"[{name}] 執行: {cmd}")

        # 執行備份指令並等待輸出完成
        # read_timeout=60 → 最多等待 60 秒讓指令執行完畢（大型設定可能需要較長時間）
        output = conn.send_command(cmd, read_timeout=60)

        # 備份完成後中斷連線，釋放設備端資源
        conn.disconnect()

        # 清除輸出中的 ANSI 控制碼，確保備份檔案為純文字格式
        output = clean_ansi(output)

        # 將備份內容寫入檔案
        with open(filepath, "w", encoding="utf-8") as f:
            # 寫入備份標頭（以 ! 開頭是 Cisco 風格的設定檔註解格式）
            f.write(f"! Backup: {name} ({host})\n")
            f.write(
                f"! Date  : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"! Type  : {device_type}\n")
            f.write("!" + "=" * 60 + "\n\n")
            # 寫入設備設定的實際內容
            f.write(output)

        log.info(f"[{name}] ✅ 備份完成 → {filepath}")

        # 備份成功後，清理此設備備份目錄中的過期備份
        purge_old_backups(backup_dir, MAX_KEEP_DAYS)

        return True  # 備份成功

    except NetmikoAuthenticationException:
        # SSH 認證失敗：帳號錯誤、密碼錯誤，或設備 ACL 禁止此 IP 存取
        log.error(f"[{name}] ❌ 認證失敗")

    except NetmikoTimeoutException:
        # SSH 連線逾時：設備不可達、Port 22 被封鎖、設備過載無回應
        log.error(f"[{name}] ❌ 連線逾時")

    except Exception as e:
        # 捕捉所有其他例外，記錄詳細錯誤訊息供排錯使用
        # 常見原因：SSH 演算法不相容、設備重啟、磁碟寫入失敗
        log.error(f"[{name}] ❌ 錯誤: {e}")

    return False  # 任何例外均視為備份失敗


def run_backup_job():
    """
    執行一輪完整的備份作業：
        遍歷 DEVICES 清單中的所有設備，依序執行備份，
        最後輸出本輪的成功與失敗統計。

    此函式在兩種情況下被呼叫：
        1. --now 模式：由 main() 直接呼叫，執行一次後程式結束
        2. --schedule 模式：由 schedule 排程器在指定時間自動呼叫
    """
    # 輸出任務開始的分隔線與時間，方便在日誌中找到每次備份的起始點
    log.info("\n" + "=" * 55)
    log.info(f"  備份任務開始 — {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    log.info("=" * 55)

    # 初始化計數器
    success, fail = 0, 0

    # 逐一備份每台設備
    for device in DEVICES:
        if backup_device(device):
            success += 1  # 備份成功
        else:
            fail += 1     # 備份失敗（已在 backup_device 中記錄詳細錯誤）

    # 輸出本輪統計結果
    log.info(f"\n  結果 ✅ 成功: {success}  ❌ 失敗: {fail}")
    log.info("=" * 55 + "\n")


def main():
    """
    程式主入口，解析命令列引數並決定執行模式：

    執行模式：
        --now      → 立即執行一次完整備份後結束
        --schedule → 啟動排程模式，程式持續運行並依 BACKUP_SCHEDULE 定時備份
        （無引數） → 預設等同 --now，立即執行一次
    """
    import argparse  # Python 標準函式庫的命令列引數解析器

    # 建立引數解析器，description 說明會顯示在 --help 輸出中
    parser = argparse.ArgumentParser(description="多廠牌網路設備自動備份")

    # 定義 --now 旗標：action="store_true" 表示出現此引數時設為 True
    parser.add_argument("--now", action="store_true", help="立即執行一次備份")

    # 定義 --schedule 旗標：啟動排程模式
    parser.add_argument("--schedule", action="store_true",
                        help="以排程模式執行（每日定時）")

    # 解析命令列引數
    args = parser.parse_args()

    # 判斷執行模式：
    # 若指定 --now，或是沒有指定任何引數（not args.schedule），則立即執行一次備份
    if args.now or not args.schedule:
        run_backup_job()

    # 若指定 --schedule，進入排程迴圈
    if args.schedule:
        log.info(f"排程模式啟動，每日 {BACKUP_SCHEDULE} 執行備份")

        # 使用 schedule 函式庫設定每日定時任務
        # every().day.at("02:00") → 每天 02:00 執行
        # .do(run_backup_job)     → 指定執行的函式
        schedule.every().day.at(BACKUP_SCHEDULE).do(run_backup_job)

        # 無限迴圈，讓程式持續運行
        while True:
            # 檢查是否有到期的排程任務需要執行
            schedule.run_pending()
            # 每 60 秒檢查一次，避免 CPU 空轉；精確度為分鐘等級
            time.sleep(60)


# ── 程式進入點 ────────────────────────────────────────────────
# 只有當此腳本被直接執行時才呼叫 main()
# 若被其他腳本 import 使用，則不會自動執行 main()
if __name__ == "__main__":
    main()
