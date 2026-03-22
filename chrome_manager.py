"""
Chrome Profile 管理器 (优化版)
功能: 扫描已有 Profile、检测抖音登录状态、启动/管理浏览器
"""

import os
import json
import sqlite3
import subprocess
import time
import shutil
import sys
from pathlib import Path
from typing import List, Dict, Optional

# 项目主目录 (从用户提供的信息中获取)
PROJECT_DIR = Path(r"C:\Users\wen\0316项目-抖音矩阵-开发者版")
# 使用与 account_manager.py 相同的 Profile 目录
PROFILES_BASE = PROJECT_DIR / "profiles"

def get_chrome_exe() -> str:
    """自动获取 Chrome 可执行文件路径"""
    paths = [
        # Chromium (优先)
        r"C:\Users\Administrator\AppData\Local\Chromium\Application\chrome.exe",
        # Google Chrome
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe")
    ]
    for p in paths:
        if os.path.exists(p):
            return p
    return "chrome.exe"

def get_chrome_user_data_path() -> str:
    """获取系统 Chrome User Data 路径"""
    return os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\User Data")

def get_profile_display_names() -> Dict[str, str]:
    """从 Local State 读取 Profile 的真实显示名称"""
    profile_names = {}
    local_state_path = os.path.join(get_chrome_user_data_path(), "Local State")
    
    if not os.path.exists(local_state_path):
        return profile_names
    
    try:
        with open(local_state_path, 'r', encoding='utf-8') as f:
            local_state = json.load(f)
        
        info_cache = local_state.get('profile', {}).get('info_cache', {})
        for profile_id, info in info_cache.items():
            name = info.get('name', profile_id)
            profile_names[profile_id] = name
    except Exception as e:
        print(f"读取 Local State 失败: {e}")
    
    return profile_names

def check_douyin_login_robust(cookie_path: str, profile_path: str = None) -> tuple:
    """更稳健的抖音登录状态检查"""
    if not os.path.exists(cookie_path):
        return False, "无Cookie文件"
    
    temp_db = f"temp_cookies_{int(time.time())}.db"
    try:
        # 使用 shutil 复制，规避文件锁定
        shutil.copy2(cookie_path, temp_db)
        conn = sqlite3.connect(temp_db)
        cursor = conn.cursor()
        
        # 兼容旧版和新版 Chrome 的 Cookie 查询
        try:
            cursor.execute("SELECT name, value FROM cookies WHERE host_key LIKE '%douyin.com%'")
            cookies = cursor.fetchall()
            
            # 找到特定的登录凭证标识 (如 n_cp, sessionid 等)
            login_indicators = ["sessionid", "n_cp", "sid_guard", "uid_tt"]
            found_indicators = [c[0] for c in cookies if c[0].lower() in login_indicators]
            
            if len(found_indicators) > 0:
                return True, f"已登录(凭证:{len(found_indicators)})"
            if len(cookies) > 10:
                return True, f"疑似登录(Cookie数:{len(cookies)})"
            
            return False, "未登录"
        except Exception as e:
            return False, f"查询失败: {e}"
        finally:
            conn.close()
    except Exception as e:
        return None, f"文件锁定或读取失败: {e}"
    finally:
        if os.path.exists(temp_db):
            try: os.remove(temp_db)
            except: pass

def scan_all_profiles() -> List[Dict]:
    """扫描所有可用 Profile（系统和项目）"""
    all_profiles = []
    display_names = get_profile_display_names()
    
    # 1. 扫描系统 Chrome Profile
    system_base = get_chrome_user_data_path()
    if os.path.exists(system_base):
        for item in os.listdir(system_base):
            p_path = os.path.join(system_base, item)
            if not os.path.isdir(p_path): continue
            
            # 识别 Profile 目录
            if item == 'Default' or item.startswith('Profile'):
                # 寻找 Cookie 文件 (路径可能不同)
                c_path = os.path.join(p_path, "Network", "Cookies")
                if not os.path.exists(c_path):
                    c_path = os.path.join(p_path, "Cookies")
                
                if os.path.exists(c_path):
                    is_logged, status_msg = check_douyin_login_robust(c_path, p_path)
                    all_profiles.append({
                        "name": display_names.get(item, item),
                        "folder_name": item,
                        "path": p_path,
                        "type": "system",
                        "is_logged_in": is_logged,
                        "status": status_msg
                    })

    # 2. 扫描项目目录下的 Profile
    if PROFILES_BASE.exists():
        for item in PROFILES_BASE.iterdir():
            if item.is_dir():
                # 项目 Profile 通常在 Default 下
                c_path = item / "Default" / "Network" / "Cookies"
                if not c_path.exists(): c_path = item / "Default" / "Cookies"
                if not c_path.exists(): c_path = item / "Network" / "Cookies"
                if not c_path.exists(): c_path = item / "Cookies"
                
                if c_path.exists():
                    is_logged, status_msg = check_douyin_login_robust(str(c_path), str(item))
                    all_profiles.append({
                        "name": item.name,
                        "folder_name": item.name,
                        "path": str(item),
                        "type": "project",
                        "is_logged_in": is_logged,
                        "status": status_msg
                    })
                    
    return all_profiles

def start_chrome_safe(profile_path: str, url: str = "https://creator.douyin.com"):
    """安全启动浏览器，避免锁定和端口冲突"""
    chrome_exe = get_chrome_exe()
    
    # 随机分配调试端口，避免冲突
    import random
    debug_port = random.randint(10000, 20000)
    
    args = [
        chrome_exe,
        f"--user-data-dir={profile_path}",
        f"--remote-debugging-port={debug_port}",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-background-networking",
        "--disable-background-timer-throttling",
        "--disable-client-side-phishing-detection",
        "--disable-default-apps",
        "--disable-hang-monitor",
        "--disable-prompt-on-repost",
        "--disable-sync",
        "--metrics-recording-only",
        "--safebrowsing-disable-auto-update",
        url
    ]
    
    print(f"正在启动浏览器 (端口: {debug_port})...")
    try:
        subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except Exception as e:
        print(f"启动失败: {e}")
        return False

if __name__ == "__main__":
    print("=" * 60)
    print("  抖音矩阵 Chrome 账号管理助手 (优化版)")
    print("=" * 60)
    print(f"项目目录: {PROJECT_DIR}")
    print(f"账号存储: {PROFILES_BASE}")
    print("-" * 60)
    
    profiles = scan_all_profiles()
    print(f"共发现 {len(profiles)} 个浏览器环境:\n")
    
    for i, p in enumerate(profiles, 1):
        tag = "[系统]" if p["type"] == "system" else "[项目]"
        status_color = "√" if p["is_logged_in"] else "X"
        print(f"{i}. {tag} {p['name']} ({p['folder_name']})")
        print(f"   状态: [{status_color}] {p['status']}")
        print(f"   位置: {p['path']}")
        print()
    
    print("-" * 60)
    print("提示: 如果状态显示 [X]，请在软件界面重新扫码登录。")
    input("\n按回车键退出程序...")
