"""
抖音矩阵 - 隐藏窗口浏览器启动器
功能: 使用 --window-position=-2000,-2000 隐藏窗口，通过CDP端口连接
"""

import os
import sys
import time
import random
import subprocess
from pathlib import Path
from typing import Optional

PROJECT_DIR = Path(r"C:\Users\wen\0316项目-抖音矩阵-开发者版")
sys.path.insert(0, str(PROJECT_DIR))

from account_manager import get_chrome_exe


class BrowserLauncher:
    """
    隐藏窗口浏览器启动器

    使用 --window-position=-2000,-2000 将窗口移到屏幕外实现隐藏，
    避免 --headless 模式被抖音检测。
    通过 Chrome DevTools Protocol (CDP) 端口连接进行控制。
    """

    def __init__(self, profile_path: str, port: Optional[int] = None):
        self.profile_path = profile_path
        self.port = port if port is not None else random.randint(19000, 19999)
        self.chrome_exe = get_chrome_exe()
        self.process: Optional[subprocess.Popen] = None
        self.page = None
        self._started = False

    def start(self) -> bool:
        """
        启动Chrome浏览器（隐藏窗口）
        使用 --window-position=-2000,-2000 将窗口移到屏幕外
        """
        profile = Path(self.profile_path)
        if not profile.exists():
            print(f"[Launcher] Profile目录不存在: {self.profile_path}")
            return False

        # 构建Chrome启动参数
        chrome_args = [
            self.chrome_exe,
            f"--user-data-dir={self.profile_path}",
            f"--remote-debugging-port={self.port}",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-sync",
            "--disable-background-networking",
            "--metrics-recording-only",
            "--safebrowsing-disable-auto-update",
            # 隐藏窗口：移到屏幕外
            "--window-position=-2000",
            "-2000",
            # 不显示通知栏等干扰
            "--disable-notifications",
            "--disable-popup-blocking",
            # 禁用自动化提示
            "--disable-automation",
            "--disable-infobars",
            # 启动时访问抖音创作者平台
            "https://creator.douyin.com",
        ]

        try:
            print(f"[Launcher] 启动隐藏窗口浏览器 (端口: {self.port})")
            print(f"[Launcher] Profile: {self.profile_path}")

            # Windows: CREATE_NO_WINDOW 隐藏控制台
            if sys.platform == "win32":
                self.process = subprocess.Popen(
                    chrome_args,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
            else:
                self.process = subprocess.Popen(
                    chrome_args,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )

            self._started = True
            print(f"[Launcher] Chrome进程已启动 (PID: {self.process.pid})")

            # 等待Chrome完全启动
            time.sleep(3)
            return True

        except Exception as e:
            print(f"[Launcher] ❌ 启动失败: {e}")
            return False

    def connect(self) -> bool:
        """
        使用DrissionPage连接Chrome
        """
        try:
            from DrissionPage import ChromiumOptions, ChromiumPage

            print(f"[Launcher] 正在连接Chrome (localhost:{self.port})...")

            # 等待端口就绪
            for attempt in range(15):
                try:
                    co = ChromiumOptions()
                    co.set_local_port(self.port)
                    self.page = ChromiumPage(addr_or_opts=co)
                    # 验证连接
                    _ = self.page.url
                    print(f"[Launcher] ✅ 连接成功")
                    return True
                except Exception:
                    time.sleep(1)
                    continue

            print(f"[Launcher] ❌ 无法连接到Chrome端口 {self.port}")
            return False

        except ImportError:
            print("[Launcher] ❌ DrissionPage未安装，请运行: pip install DrissionPage")
            return False
        except Exception as e:
            print(f"[Launcher] ❌ 连接失败: {e}")
            return False

    def get_page(self):
        """获取已连接的Page对象"""
        return self.page

    def is_running(self) -> bool:
        """检查浏览器是否在运行"""
        if not self.process:
            return False
        return self.process.poll() is None

    def stop(self):
        """关闭浏览器"""
        if self.page:
            try:
                self.page.quit()
            except Exception:
                pass
            self.page = None

        if self.process:
            try:
                if sys.platform == "win32":
                    # 强制终止Chrome进程
                    subprocess.run(
                        f"taskkill /F /PID {self.process.pid}",
                        shell=True,
                        capture_output=True,
                    )
                else:
                    self.process.terminate()
            except Exception:
                pass
            self.process = None

        self._started = False
        print(f"[Launcher] 浏览器已关闭")

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.stop()


def test_launcher(profile_path: str, port: int):
    """测试浏览器启动和连接"""
    print(f"\n{'='*50}")
    print(f"测试: 启动隐藏窗口浏览器")
    print(f"Profile: {profile_path}")
    print(f"端口: {port}")
    print(f"{'='*50}\n")

    launcher = BrowserLauncher(profile_path, port)

    if not launcher.start():
        print("❌ 启动失败")
        return False

    if not launcher.connect():
        print("❌ 连接失败")
        launcher.stop()
        return False

    print(f"\n✅ 浏览器启动并连接成功!")
    if launcher.page:
        print(f"当前URL: {launcher.page.url}")

    # 截图测试
    try:
        screenshot_path = PROJECT_DIR / "logs" / f"test_launcher_{int(time.time())}.png"
        screenshot_path.parent.mkdir(exist_ok=True)
        if launcher.page:
            launcher.page.get_screenshot(path=str(screenshot_path))
        print(f"截图已保存: {screenshot_path}")
    except Exception as e:
        print(f"截图失败: {e}")

    launcher.stop()
    return True


if __name__ == "__main__":
    if len(sys.argv) >= 2:
        if sys.argv[1] == "test":
            # python browser_launcher.py test profile_name port
            name = sys.argv[2] if len(sys.argv) > 2 else "test"
            port = int(sys.argv[3]) if len(sys.argv) > 3 else 19001
            sys.path.insert(0, str(PROJECT_DIR))
            from account_manager import AccountManager
            manager = AccountManager()
            profile_path = manager.get_profile_path(name)
            if not profile_path:
                # 尝试直接使用路径
                profile_path = str(PROJECT_DIR / "profiles" / name)
            test_launcher(profile_path, port)
        else:
            print("用法: python browser_launcher.py test [profile_name] [port]")
    else:
        print("用法: python browser_launcher.py test [profile_name] [port]")
