"""
抖音矩阵 - 账号管理器 v2
功能: 创建/删除/切换独立账号Profile，检测登录状态
每个账号使用独立的Chrome Profile + 独立端口
"""

import os
import sys
import json
import shutil
import sqlite3
import random
from pathlib import Path
from typing import List, Dict, Optional
from datetime import datetime

# 项目根目录
PROJECT_DIR = Path(r"C:\Users\wen\0316项目-抖音矩阵-开发者版")
PROFILES_BASE = PROJECT_DIR / "profiles"
ACCOUNTS_DB = PROFILES_BASE / "accounts.json"


def get_chrome_exe() -> str:
    """自动获取 Chrome 可执行文件路径"""
    paths = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
    ]
    for p in paths:
        if os.path.exists(p):
            return p
    return "chrome.exe"


def _get_cookie_path(profile_dir: Path) -> Optional[str]:
    """查找Chrome Cookie文件路径"""
    candidates = [
        profile_dir / "Default" / "Network" / "Cookies",
        profile_dir / "Default" / "Cookies",
        profile_dir / "Network" / "Cookies",
        profile_dir / "Cookies",
    ]
    for p in candidates:
        if p.exists():
            return str(p)
    return None


def _check_login_via_cookies(cookie_path: str) -> tuple:
    """通过Cookie文件检测抖音登录状态"""
    if not cookie_path or not os.path.exists(cookie_path):
        return False, "无Cookie文件"

    # 复制到临时文件避免锁定（使用绝对路径）
    temp_db = os.path.join(PROFILES_BASE, f"temp_cookies_{random.randint(10000, 99999)}.db")
    try:
        shutil.copy2(cookie_path, temp_db)
        conn = sqlite3.connect(temp_db)
        cursor = conn.cursor()

        # 检查任何 douyin.com 域名的 cookie
        cursor.execute(
            "SELECT name, value FROM cookies WHERE host_key LIKE '%douyin.com%' OR host_key LIKE '%tiktok.com%'"
        )
        cookies = cursor.fetchall()
        conn.close()

        if cookies:
            # 检查是否有有效的登录凭证
            for name, value in cookies:
                # sessionid 类 cookie 通常以"_"结尾且长度较长
                if name and value and len(str(value)) > 20:
                    # 检查是否包含常见的session标记
                    if any(marker in name.lower() for marker in ['session', 'sid', 'token', 'uid', 'ssid', 'csrf']):
                        return True, f"已登录({name})"
            
            # 如果没找到标准session cookie，检查cookie数量
            if len(cookies) >= 3:
                return True, f"有Cookie({len(cookies)}个)"
        
        return False, "未登录抖音"
    except Exception as e:
        return False, f"检测失败:{e}"
    finally:
        if os.path.exists(temp_db):
            try:
                os.remove(temp_db)
            except:
                pass


class AccountManager:
    """抖音矩阵账号管理器 - 支持多账号独立Profile"""

    def __init__(self, profiles_base: Optional[Path] = None):
        self.profiles_base = profiles_base or PROFILES_BASE
        self.profiles_base.mkdir(exist_ok=True, parents=True)
        self._ensure_accounts_db()

    def _ensure_accounts_db(self):
        """确保账号数据库存在"""
        if not ACCOUNTS_DB.exists():
            self._save_accounts({})

    def _load_accounts(self) -> Dict:
        """加载账号数据"""
        try:
            with open(ACCOUNTS_DB, 'r', encoding='utf-8') as f:
                return json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            return {}

    def _save_accounts(self, accounts: Dict):
        """保存账号数据"""
        with open(ACCOUNTS_DB, 'w', encoding='utf-8') as f:
            json.dump(accounts, f, ensure_ascii=False, indent=2)

    def _generate_id(self) -> str:
        """生成唯一账号ID"""
        accounts = self._load_accounts()
        existing_ids = [int(a['id'].split('_')[1]) for a in accounts.values() if a['id'].startswith('acc_')]
        if not existing_ids:
            return "acc_001"
        return f"acc_{max(existing_ids) + 1:03d}"

    def _get_available_port(self) -> int:
        """获取可用端口（19000-20000范围）"""
        return random.randint(19000, 20000)

    # ---- CRUD ----

    def create_account(self, name: str) -> Dict:
        """创建新账号Profile（独立浏览器实例）"""
        safe_name = name.strip().replace(" ", "_").replace("/", "_").replace("\\", "_")
        if not safe_name:
            return {"success": False, "error": "账号名称不能为空"}

        # 检查是否已存在
        accounts = self._load_accounts()
        for acc in accounts.values():
            if acc["name"] == safe_name:
                return {"success": False, "error": f"账号 '{safe_name}' 已存在"}

        # 生成ID和端口
        account_id = self._generate_id()
        port = self._get_available_port()

        # 创建Profile目录
        profile_dir = self.profiles_base / account_id
        default_dir = profile_dir / "Default"
        default_dir.mkdir(parents=True, exist_ok=True)

        # 创建必要配置
        prefs = default_dir / "Preferences"
        prefs.write_text(
            json.dumps({
                "account_manager": {"enabled": False},
                "profile": {"name": safe_name},
            }, ensure_ascii=False),
            encoding="utf-8"
        )

        # 保存账号信息
        account_info = {
            "id": account_id,
            "name": safe_name,
            "profile_path": str(profile_dir),
            "port": port,
            "created_at": datetime.now().isoformat(),
            "last_used": None,
            "is_logged_in": False
        }

        accounts[account_id] = account_info
        self._save_accounts(accounts)

        print(f"[账号管理] ✅ 创建账号成功: {safe_name}")
        print(f"[账号管理]   ID: {account_id}, 端口: {port}")
        print(f"[账号管理]   路径: {profile_dir}")
        print(f"[账号管理]   请打开浏览器扫码登录一次")

        return {
            "success": True,
            "account_id": account_id,
            "name": safe_name,
            "profile_path": str(profile_dir),
            "port": port
        }

    def delete_account(self, account_id: str) -> Dict:
        """删除账号Profile"""
        accounts = self._load_accounts()

        if account_id not in accounts:
            # 尝试按名称查找
            for acc_id, acc in accounts.items():
                if acc["name"] == account_id:
                    account_id = acc_id
                    break
            else:
                return {"success": False, "error": f"账号 '{account_id}' 不存在"}

        profile_dir = Path(accounts[account_id]["profile_path"])

        # 删除Profile目录
        if profile_dir.exists():
            shutil.rmtree(profile_dir)

        # 删除账号记录
        del accounts[account_id]
        self._save_accounts(accounts)

        return {"success": True, "message": f"账号已删除"}

    def import_chromium_profile(self, chromium_profile_path: str, name: str) -> Dict:
        """
        导入Chromium Profile到系统
        
        Args:
            chromium_profile_path: Chromium Profile路径
            name: 账号名称
            
        Returns:
            账号信息
        """
        safe_name = name.strip().replace(" ", "_")
        if not safe_name:
            return {"success": False, "error": "账号名称不能为空"}
        
        # 检查是否已存在
        accounts = self._load_accounts()
        for acc in accounts.values():
            if acc["name"] == safe_name:
                return {"success": False, "error": f"账号 '{safe_name}' 已存在"}
        
        # 检查源路径是否存在
        source_path = Path(chromium_profile_path)
        if not source_path.exists():
            return {"success": False, "error": "源Profile路径不存在"}
        
        # 生成ID和端口
        account_id = self._generate_id()
        port = self._get_available_port()
        
        # 创建本地Profile目录
        local_profile_dir = self.profiles_base / account_id
        local_default_dir = local_profile_dir / "Default"
        local_default_dir.mkdir(parents=True, exist_ok=True)
        
        # 复制Cookie文件
        cookie_paths = [
            source_path / "Network" / "Cookies",
            source_path / "Cookies",
        ]
        
        copied = False
        for src_cookie in cookie_paths:
            if src_cookie.exists():
                dst_cookie = local_default_dir / "Network" / "Cookies"
                dst_cookie.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src_cookie, dst_cookie)
                copied = True
                break
        
        if not copied:
            return {"success": False, "error": "未找到Cookie文件"}
        
        # 复制Preferences
        prefs_paths = [
            source_path / "Preferences",
            source_path / "Default" / "Preferences",
        ]
        for src_prefs in prefs_paths:
            if src_prefs.exists():
                dst_prefs = local_default_dir / "Preferences"
                shutil.copy2(src_prefs, dst_prefs)
                break
        
        # 保存账号信息
        cookie_path = str(local_default_dir / "Network" / "Cookies")
        is_logged, status_msg = _check_login_via_cookies(cookie_path)
        
        account_info = {
            "id": account_id,
            "name": safe_name,
            "profile_path": str(local_default_dir),
            "port": port,
            "source": "chromium",
            "source_path": str(source_path),
            "created_at": datetime.now().isoformat(),
            "last_used": None,
            "is_logged_in": is_logged
        }
        
        accounts[account_id] = account_info
        self._save_accounts(accounts)
        
        return {
            "success": True,
            "account_id": account_id,
            "name": safe_name,
            "profile_path": str(local_default_dir),
            "port": port,
            "is_logged_in": is_logged,
            "status": status_msg
        }

    def list_accounts(self) -> List[Dict]:
        """列出所有账号"""
        accounts = self._load_accounts()
        result = []

        for account_id, acc in accounts.items():
            profile_path = acc.get("profile_path", "")
            cookie_path = _get_cookie_path(Path(profile_path)) if profile_path else None
            is_logged, status_msg = _check_login_via_cookies(cookie_path) if cookie_path else (False, "无Cookie")

            result.append({
                "id": account_id,
                "name": acc["name"],
                "profile_path": acc["profile_path"],
                "port": acc["port"],
                "is_logged_in": is_logged,
                "status": status_msg,
                "last_used": acc.get("last_used"),
                "created_at": acc.get("created_at")
            })

        return sorted(result, key=lambda x: x["created_at"] or "")

    def get_account(self, identifier: str) -> Optional[Dict]:
        """获取账号（支持ID或名称）"""
        accounts = self._load_accounts()

        # 先按ID查找
        if identifier in accounts:
            return accounts[identifier]

        # 再按名称查找
        for acc in accounts.values():
            if acc["name"] == identifier:
                return acc

        return None

    def get_profile_path(self, identifier: str) -> Optional[str]:
        """获取账号Profile路径"""
        account = self.get_account(identifier)
        return account["profile_path"] if account else None

    def get_port(self, identifier: str) -> Optional[int]:
        """获取账号调试端口"""
        account = self.get_account(identifier)
        return account["port"] if account else None

    def check_login_status(self, identifier: str) -> Dict:
        """检测账号登录状态"""
        account = self.get_account(identifier)
        if not account:
            return {"logged_in": False, "need_login": True, "error": "账号不存在"}

        cookie_path = _get_cookie_path(Path(account["profile_path"]))
        if not cookie_path:
            return {"logged_in": False, "need_login": True, "error": "无Cookie文件"}

        is_logged, msg = _check_login_via_cookies(cookie_path)
        return {
            "logged_in": is_logged,
            "need_login": not is_logged,
            "status": msg
        }

    def update_last_used(self, identifier: str):
        """更新最后使用时间"""
        accounts = self._load_accounts()
        account = self.get_account(identifier)
        if account:
            accounts[account["id"]]["last_used"] = datetime.now().isoformat()
            self._save_accounts(accounts)

    def refresh_login_status(self) -> List[Dict]:
        """刷新所有账号的登录状态"""
        accounts = self.list_accounts()
        for acc in accounts:
            cookie_path = _get_cookie_path(Path(acc["profile_path"]))
            is_logged, status_msg = _check_login_via_cookies(cookie_path) if cookie_path else (False, "无Cookie")
            acc["is_logged_in"] = is_logged
            acc["status"] = status_msg
        return accounts


# ---- CLI ----

def main():
    if len(sys.argv) < 2:
        print("用法: python account_manager.py <command> [args]")
        print("命令:")
        print("  create <name>     - 创建新账号")
        print("  delete <id/name>  - 删除账号")
        print("  list             - 列出所有账号")
        print("  status <id/name>  - 检测登录状态")
        print("  refresh          - 刷新所有账号状态")
        return

    cmd = sys.argv[1].lower()
    manager = AccountManager()

    if cmd == "create":
        if len(sys.argv) < 3:
            print("错误: 请提供账号名称")
            return
        result = manager.create_account(sys.argv[2])
        print(json.dumps(result, ensure_ascii=False, indent=2))

    elif cmd == "delete":
        if len(sys.argv) < 3:
            print("错误: 请提供账号ID或名称")
            return
        result = manager.delete_account(sys.argv[2])
        print(json.dumps(result, ensure_ascii=False, indent=2))

    elif cmd == "list":
        accounts = manager.list_accounts()
        print(f"共 {len(accounts)} 个账号:")
        for a in accounts:
            status = "✅" if a["is_logged_in"] else "❌"
            print(f"  [{status}] [{a['id']}] {a['name']} (端口:{a['port']}) - {a['status']}")

    elif cmd == "status":
        if len(sys.argv) < 3:
            print("错误: 请提供账号ID或名称")
            return
        result = manager.check_login_status(sys.argv[2])
        print(json.dumps(result, ensure_ascii=False, indent=2))

    elif cmd == "refresh":
        accounts = manager.refresh_login_status()
        print(f"已刷新 {len(accounts)} 个账号状态")

    elif cmd == "scan-chromium":
        profiles = scan_chromium_profiles()
        print(f"发现 {len(profiles)} 个Chromium Profile:")
        for p in profiles:
            status = "已登录抖音" if p.get("has_douyin") else "未登录"
            print(f"  - {p['name']}: {status}")

    elif cmd == "import-chromium":
        if len(sys.argv) < 4:
            print("用法: import-chromium <profile_path> <name>")
            return
        result = manager.import_chromium_profile(sys.argv[2], sys.argv[3])
        print(json.dumps(result, ensure_ascii=False, indent=2))

    else:
        print(f"未知命令: {cmd}")


# ============ 扫描Chromium Profiles ============

def _get_profile_display_name(prefs_path: Path) -> str:
    """从Preferences读取Profile自定义名称"""
    try:
        if not prefs_path.exists():
            return ""
        try:
            with open(prefs_path, 'r', encoding='utf-8') as f:
                prefs = json.load(f)
        except:
            # 尝试GBK编码
            with open(prefs_path, 'r', encoding='gbk', errors='ignore') as f:
                prefs = json.load(f)
        # 尝试多个可能的字段
        name = prefs.get('profile', {}).get('name', '') or \
               prefs.get('credentials_enable_service', '') or ''
        return name.strip()
    except:
        return ""


def _get_profile_names_from_local_state(chromium_base: Path) -> Dict[str, str]:
    """从Local State读取所有Profile的自定义名称"""
    local_state_path = chromium_base / "Local State"
    try:
        if not local_state_path.exists():
            return {}
        with open(local_state_path, 'r', encoding='utf-8') as f:
            local_state = json.load(f)
        info_cache = local_state.get('profile', {}).get('info_cache', {})
        return {k: v.get('name', '') for k, v in info_cache.items()}
    except:
        return {}


def scan_chromium_profiles() -> List[Dict]:
    """
    扫描Chromium中的所有Profile，检测抖音登录状态
    
    Returns:
        [{name, path, has_douyin, cookies_count, display_name}, ...]
    """
    # Chromium User Data 路径
    chromium_base = Path(os.path.expandvars(r"%LOCALAPPDATA%\Chromium\User Data"))
    
    if not chromium_base.exists():
        chromium_base = Path(r"C:\Users\Administrator\AppData\Local\Chromium\User Data")
    
    if not chromium_base.exists():
        return []
    
    # 从Local State获取Profile名称映射
    profile_names = _get_profile_names_from_local_state(chromium_base)
    
    profiles = []
    
    # 扫描Default和所有Profile
    search_names = ["Default"] + [f"Profile {i}" for i in range(1, 20)]
    
    for name in search_names:
        profile_dir = chromium_base / name
        if not profile_dir.exists():
            continue
        
        # 查找Cookie文件
        cookie_paths = [
            profile_dir / "Network" / "Cookies",
            profile_dir / "Cookies",
        ]
        
        cookie_path = None
        for cp in cookie_paths:
            if cp.exists():
                cookie_path = str(cp)
                break
        
        if not cookie_path:
            continue
        
        # 检测抖音登录
        has_douyin, msg = _check_login_via_cookies(cookie_path)
        
        # 从Local State获取显示名称
        display_name = profile_names.get(name, '') or profile_names.get(name.replace(' ', ''), '')
        
        profiles.append({
            "name": name,
            "path": str(profile_dir),
            "has_douyin": has_douyin,
            "status": msg,
            "is_default": name == "Default",
            "display_name": display_name
        })
    
    return profiles


# 单例模式
_manager_instance = None

def get_account_manager():
    """获取AccountManager单例实例"""
    global _manager_instance
    if _manager_instance is None:
        _manager_instance = AccountManager()
    return _manager_instance


if __name__ == "__main__":
    main()
