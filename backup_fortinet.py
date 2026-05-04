#!/usr/bin/env python3
"""
╔══════════════════════════════════════════════════════════════╗
║          Fortinet FortiGate 自動化備份腳本                   ║
║  支援裝置: Fortinet FortiGate（FortiOS）                     ║
║  連線方式: SSH（透過 Paramiko 函式庫直接操作 Shell）          ║
║  安裝依賴: pip install paramiko                              ║
╚══════════════════════════════════════════════════════════════╝

使用方式:
    python backup_fortinet.py

備份結果:
    - 備份檔案儲存於 BACKUP_DIR 指定目錄（副檔名 .conf）
    - 執行日誌同步寫入 backup_fortinet.log 及終端機

備註:
    FortiGate 的 SSH Shell 行為與一般 Linux 不同，使用 Paramiko
    直接控制互動式 Shell，可正確處理分頁輸出（-- More -- 提示）
    以及 ANSI 終端控制碼的清除。
"""

# ── 標準函式庫 ────────────────────────────────────────────────
import os       # 處理目錄建立、路徑組合等檔案系統操作
import re       # 正規表示式，用於清除 ANSI 控制碼
import time     # 提供 sleep() 函式，讓 SSH Shell 有足夠時間回應
import logging  # 記錄執行日誌

# ── 第三方函式庫 ──────────────────────────────────────────────
# Paramiko：Python 的 SSH2 協定實作函式庫，提供底層 SSH 連線控制
# 相較於 Netmiko，Paramiko 更適合需要操作互動式 Shell 的設備（如 FortiGate）
import paramiko

from datetime import datetime  # 取得當前時間，用於產生備份檔名時間戳記


# ══════════════════════════════════════════════════════════════
#  ▼▼▼  設定區：請依實際環境修改以下內容  ▼▼▼
# ══════════════════════════════════════════════════════════════

# 備份檔案儲存目錄（若不存在會自動建立）
BACKUP_DIR = "./backups/fortinet"

# 要備份的設備清單，每個 dict 代表一台 FortiGate 設備
# 欄位說明：
#   host     → 設備管理 IP 位址
#   username → SSH 登入帳號（通常為 admin）
#   password → SSH 登入密碼
#   port     → SSH 連接埠（預設 22）
#   vdom     → 要備份的 VDOM 名稱；若無 VDOM 功能填 "root"；
#               若要備份 Global 設定填 "global"
DEVICES = [
    {
        "host": "192.168.1.254",
        "username": "admin",
        "password": "yourpassword",
        "port": 22,
        "vdom": "root",           # 若無 VDOM 可填 "root"（預設 VDOM）
    },
    {
        "host": "192.168.2.254",
        "username": "admin",
        "password": "yourpassword",
        "port": 22,
        "vdom": "root",
    },
]

# ══════════════════════════════════════════════════════════════


# ── 日誌設定 ──────────────────────────────────────────────────
# 同時輸出到日誌檔案與終端機，方便即時監控與事後查閱
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler("backup_fortinet.log", encoding="utf-8"),  # 寫入日誌檔案
        logging.StreamHandler(),                     # 輸出至終端機
    ],
)
log = logging.getLogger(__name__)


def ssh_send(shell, command: str, wait: float = 2.0) -> str:
    """
    透過互動式 SSH Shell 發送單一指令並等待回應。

    FortiGate 的 SSH 是互動式 Shell（類似手動操作終端機），
    無法像一般 SSH 那樣直接執行指令後立即取得完整輸出，
    必須發送指令 → 等待 → 讀取緩衝區。

    參數:
        shell   : Paramiko 的互動式 Shell 物件（invoke_shell() 的回傳值）
        command : 要執行的指令字串（不需自行加換行符）
        wait    : 發送指令後等待設備回應的秒數（預設 2 秒）
                  較複雜的指令（如 show full-configuration）需要更長的等待時間

    回傳:
        str: 設備回應的原始文字內容（可能含 ANSI 控制碼）
    """
    # 發送指令並加上換行符（相當於按下 Enter 鍵）
    shell.send(command + "\n")

    # 等待設備處理並產生回應
    time.sleep(wait)

    output = ""
    # 持續從緩衝區讀取資料，直到緩衝區為空
    # recv_ready() 檢查是否還有資料可讀
    while shell.recv_ready():
        # recv(65535) 每次最多讀取 65535 bytes（約 64KB）
        # decode 將 bytes 轉為字串，errors="replace" 避免解碼失敗
        output += shell.recv(65535).decode("utf-8", errors="replace")
        time.sleep(0.3)  # 短暫等待，確保緩衝區中的資料全部讀完

    return output


def backup_device(device: dict) -> bool:
    """
    對單一 FortiGate 設備執行備份。

    流程：
        1. 建立 SSH 連線（使用 Paramiko SSHClient）
        2. 開啟互動式 Shell
        3. 若設定了 VDOM，切換至對應 VDOM 上下文
        4. 執行 show full-configuration 取得完整設定
        5. 處理 FortiGate 分頁輸出（-- More -- 提示）
        6. 清除 ANSI 控制碼，保留純文字設定內容
        7. 將結果寫入備份檔案

    參數:
        device (dict): 設備連線資訊（參見 DEVICES 清單格式）

    回傳:
        bool: 備份成功回傳 True，失敗回傳 False
    """
    host = device["host"]

    # 產生時間戳記，格式範例：20250501_143025
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    # 確保備份目錄存在
    os.makedirs(BACKUP_DIR, exist_ok=True)

    # 備份檔案路徑，使用 .conf 副檔名表示 FortiGate 設定檔
    filepath = os.path.join(BACKUP_DIR, f"{host}_{timestamp}.conf")

    # 建立 Paramiko SSH 客戶端物件
    client = paramiko.SSHClient()

    # 設定 Host Key 驗證策略：
    # AutoAddPolicy → 自動接受未知的主機金鑰（適合內部管理環境，不建議用於公網）
    # 若需更嚴格的安全性，可改為 RejectPolicy 並預先匯入主機金鑰
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())

    try:
        log.info(f"[{host}] 正在連線...")

        # 建立 SSH 連線，各參數說明：
        #   look_for_keys=False → 不自動尋找本機的 SSH 私鑰檔案
        #   allow_agent=False   → 不使用 SSH Agent（確保只用密碼認證）
        #   timeout=15          → 連線逾時時間（秒），避免程式永久等待
        client.connect(
            hostname=host,
            port=device["port"],
            username=device["username"],
            password=device["password"],
            look_for_keys=False,
            allow_agent=False,
            timeout=15,
        )

        # 開啟互動式 Shell 模擬終端機操作
        # width=300, height=1000 設定終端機大小，
        # 較大的寬度可避免長行被自動折行，較大的高度讓分頁更慢出現
        shell = client.invoke_shell(width=300, height=1000)

        # 等待 Shell 完全就緒並顯示登入提示（banner、MOTD 等）
        time.sleep(2)

        # 清空接收緩衝區，丟棄登入時顯示的歡迎訊息（banner），
        # 避免這些內容混入備份輸出中
        shell.recv(65535)

        # ── VDOM 切換 ─────────────────────────────────────────
        # FortiGate 支援虛擬網域（VDOM）功能，每個 VDOM 有獨立的設定
        # 若要備份特定 VDOM 的設定，需先切換至該 VDOM 的設定上下文
        vdom = device.get("vdom", "root")

        # "global" 表示備份全域設定，不需進入 VDOM 模式
        # 其他值（如 "root"、"customer-a"）則需切換 VDOM
        if vdom and vdom != "global":
            ssh_send(shell, "config vdom")   # 進入 VDOM 設定模式
            ssh_send(shell, f"edit {vdom}")  # 選擇指定的 VDOM

        log.info(f"[{host}] 正在取得設定...")

        # 執行 show full-configuration 取得 VDOM（或全域）的完整設定
        # wait=5.0 因為這個指令輸出量大，需要更長的等待時間
        output = ssh_send(shell, "show full-configuration", wait=5.0)

        # ── 分頁處理（More Prompt）────────────────────────────
        # 當設定內容超過一頁時，FortiGate 會顯示 "-- More --" 並暫停輸出，
        # 需要發送空白鍵（" "）繼續顯示下一頁
        full_output = output
        while "-- More --" in output:
            # 發送空白鍵，相當於在終端機按下空白鍵繼續捲頁
            output = ssh_send(shell, " ", wait=2.0)
            # 將每頁的輸出累加到完整結果中
            full_output += output

        # ── 清除 ANSI 控制碼 ──────────────────────────────────
        # SSH 互動式 Shell 的輸出中夾雜著 ANSI escape codes（終端機顏色與控制符號）
        # 例如：\x1b[32m（綠色文字）、\x1b[K（清除行尾）等
        # 使用正規表示式將這些控制碼全部移除，保留純文字設定內容
        # \x1b        → ESC 字元（ASCII 27）
        # \[[0-9;]*   → [ 後接數字與分號的組合（參數）
        # [mK]        → 終端機指令字元（m=顏色, K=清除行）
        # \r          → 回車符（Windows 換行的 \r\n 中的 \r）
        clean = re.sub(r"\x1b\[[0-9;]*[mK]|\r", "", full_output)

        # 將清理後的設定寫入備份檔案
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(clean)

        log.info(f"[{host}] ✅ 備份完成 → {filepath}")
        return True  # 備份成功

    except paramiko.AuthenticationException:
        # SSH 帳號或密碼錯誤
        log.error(f"[{host}] ❌ 認證失敗，請確認帳號密碼")

    except paramiko.SSHException as e:
        # SSH 協定層級的錯誤，例如：
        #   - 設備不支援目前的 SSH 加密演算法
        #   - SSH 版本不相容
        #   - 連線在傳輸過程中被中斷
        log.error(f"[{host}] ❌ SSH 錯誤: {e}")

    except Exception as e:
        # 其他未預期的錯誤（網路中斷、磁碟滿等）
        log.error(f"[{host}] ❌ 發生錯誤: {e}")

    finally:
        # finally 區塊無論是否發生例外都會執行
        # 確保 SSH 連線一定會被關閉，避免資源洩漏
        client.close()

    return False  # 任何例外皆回傳 False


def main():
    """
    主程式入口：
        依序備份 DEVICES 清單中的所有 FortiGate 設備，
        最後統計並顯示成功與失敗數量。
    """
    log.info("=" * 50)
    log.info("Fortinet 備份任務開始")
    log.info("=" * 50)

    # 初始化計數器
    results = {"success": 0, "fail": 0}

    # 逐一備份每台設備
    for device in DEVICES:
        ok = backup_device(device)
        results["success" if ok else "fail"] += 1

    # 輸出最終統計結果
    log.info(f"\n備份結束 ✅ 成功: {results['success']}  ❌ 失敗: {results['fail']}")


# ── 程式進入點 ────────────────────────────────────────────────
if __name__ == "__main__":
    main()
