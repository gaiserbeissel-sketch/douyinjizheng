import pyautogui
import pyperclip
import time
import os
import logging
from datetime import datetime
import pygetwindow as gw

# ==========================================
# [日志系统配置]
# ==========================================
LOG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs")
if not os.path.exists(LOG_DIR):
    os.makedirs(LOG_DIR)

# 每天生成一个独立的日志文件
log_filename = os.path.join(LOG_DIR, f"rpa_publish_{datetime.now().strftime('%Y%m%d')}.log")

# 配置专属 Logger
logger = logging.getLogger("RPA_Engine")
logger.setLevel(logging.INFO)

# 防止重复添加 Handler 导致日志打印多次
if not logger.handlers:
    file_handler = logging.FileHandler(log_filename, encoding='utf-8')
    file_handler.setLevel(logging.INFO)
    
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    
    formatter = logging.Formatter('%(asctime)s - [%(levelname)s] - %(message)s')
    file_handler.setFormatter(formatter)
    console_handler.setFormatter(formatter)
    
    logger.addHandler(file_handler)
    logger.addHandler(console_handler)
# ==========================================


class RPAPublisher:
    def __init__(self, account_name: str):
        self.account_name = account_name
        # 动态拼接快捷方式路径
        self.shortcuts_dir = r"C:\Users\wen\0316项目-抖音矩阵-开发者版\快捷方式"
        self.shortcut_path = os.path.join(self.shortcuts_dir, f"{self.account_name} - Chromium.lnk")
        self.upload_url = "https://creator.douyin.com/creator-micro/content/upload"
        self.wait_processing_time = 20
        logger.info(f"实例化 RPA 引擎，目标账号: [{self.account_name}]")

    def _force_focus_Chromium(self):
        """抢夺焦点"""
        logger.info(f"[军令] 正在锁定目标：{self.account_name} 的 Chromium 浏览器...")
        all_windows = gw.getAllTitles()
        target_window = None

        for title in all_windows:
            if title and "Chromium" in title:
                if "Google Chrome" not in title:
                    target_window = gw.getWindowsWithTitle(title)[0]
                    break

        if target_window:
            try:
                if target_window.isMinimized:
                    target_window.restore()
                target_window.activate()
                logger.info(f"  [战报] 焦点夺取成功：{target_window.title}")
                time.sleep(1)
                return True
            except Exception as e:
                logger.error(f"  [溃败] 窗口锁定失败: {e}")
                return False
        else:
            logger.warning("  [警报] 未找到目标窗口！")
            return False

    def _inject_js_to_browser(self, js_code, action_name):
        """统一 JS 注入器"""
        logger.info(f"  [{action_name}] 准备注入木马指令...")
        pyperclip.copy(js_code)
        time.sleep(0.5)

        pyautogui.hotkey('alt', 'd')
        time.sleep(0.5)
        pyautogui.press('backspace')
        time.sleep(0.2)

        pyautogui.hotkey('ctrl', 'v')
        time.sleep(0.5)
        pyautogui.press('home')
        time.sleep(0.2)
        pyautogui.press('delete')
        time.sleep(0.2)

        pyautogui.press('enter')
        logger.info(f"  [{action_name}] 击发完成！")

    def _handle_file_dialog(self, file_path):
        """接管 Windows 原生文件对话框"""
        logger.info("  [跨界战术] 准备接管 Windows 文件弹窗...")
        time.sleep(2)
        pyperclip.copy(file_path)
        time.sleep(0.5)
        pyautogui.hotkey('ctrl', 'v')
        time.sleep(0.5)
        pyautogui.press('enter')
        logger.info(f"  [通报] 文件装填完成: {os.path.basename(file_path)}")

    def _wait_for_upload_success(self):
        """雷达轮询探测上传状态"""
        logger.info("  [雷达扫描] 开始监控视频上传进度...")
        probe_js = '_javascript:(function(){ var done = Array.from(document.querySelectorAll("div,span,button")).some(e => e.innerText === "重新上传" || e.innerText === "选择封面"); var t = document.createElement("textarea"); t.value = done ? "READY" : "WAITING"; document.body.appendChild(t); t.select(); document.execCommand("copy"); document.body.removeChild(t); })();'
        
        for i in range(15):
            pyperclip.copy("SCANNING")
            
            pyautogui.hotkey('alt', 'd')
            time.sleep(0.5)
            pyautogui.press('backspace')
            pyperclip.copy(probe_js)
            time.sleep(0.2)
            pyautogui.hotkey('ctrl', 'v')
            time.sleep(0.2)
            pyautogui.press('home')
            pyautogui.press('delete')
            pyautogui.press('enter')
            
            time.sleep(1)
            result = pyperclip.paste()
            
            if result == "READY":
                logger.info("    [战报] 雷达确认：视频已上传并解析完毕！")
                time.sleep(2)
                return True
                
            logger.info(f"    [侦察] 仍在上传中... (第 {i+1}/15 次扫描)")
            time.sleep(3)
            
        logger.warning("  [警报] 上传等待超时(约60秒)，强制执行后续流程！")

    def _fill_title_and_tags(self, title, tags):
        """动态填入前端传来的标题和话题"""
        if not title and not tags:
            return

        logger.info(f"  [信息注入] 准备填入标题与话题...")
        tags_str = ""
        if tags:
            tags_str = " ".join([t if t.startswith('#') else f"#{t}" for t in tags])
            
        full_text = f"{title} {tags_str}".strip()
        logger.info(f"    [生成文案] {full_text}")

        pyautogui.click(600, 600)
        time.sleep(0.5)
        
        js_fill = f'_javascript:var editor=document.querySelector(\'[contenteditable="true"]\'); if(editor){{ editor.innerText="{full_text}"; editor.dispatchEvent(new Event("input", {{bubbles:true}})); editor.dispatchEvent(new Event("blur", {{bubbles:true}})); }}'
        self._inject_js_to_browser(js_fill, "填入文案")
        time.sleep(1)

    # =====================================================================
    # 【核心风控模块】：验证码检测与异常处理
    # =====================================================================
    def _detect_verification_code(self):
        """【防御升级】无损检测验证码与短信拦截"""
        logger.info("  [安保扫描] 正在探测页面是否被验证码/短信拦截...")
        
        # 绝对单行字符串，严防回车导致浏览器触发谷歌搜索！
        probe_js = '_javascript:(function(){ var text = document.body.innerText; var hasCaptcha = text.includes("短信验证") || text.includes("安全验证") || text.includes("滑动拼图") || document.querySelector(".geetest_panel, .nc_wrapper, .secsdk-captcha-drag-icon"); var t = document.createElement("textarea"); t.value = hasCaptcha ? "CAPTCHA_DETECTED" : "SAFE"; document.body.appendChild(t); t.select(); document.execCommand("copy"); document.body.removeChild(t); })();'
        
        pyperclip.copy("SCANNING")
        self._inject_js_to_browser(probe_js, "验证码探针")
        time.sleep(1)
        
        # 盲点屏幕左侧边缘安全区，收起地址栏下拉框！
        pyautogui.click(10, 400) 
        time.sleep(0.5)
        
        result = pyperclip.paste()
        if result == "CAPTCHA_DETECTED":
            self._handle_verification_code()
            return True
            
        return False

    def _handle_verification_code(self):
        """处理验证码: 记录日志并关闭浏览器"""
        logger.warning("  [战术撤退] 检测到验证码，需要人工处理，已战术跳过当前账号！")
        os.system(f'taskkill /F /FI "WINDOWTITLE eq *Chromium*" >nul 2>&1')
    # =====================================================================

    def publish(self, video_path: str, title: str = "", tags: list = None):
        """主控流程：被任务调度器调用"""
        logger.info(f"========== 开始执行 RPA 自动发布 ==========")
        logger.info(f"视频路径: {video_path}")
        
        if not os.path.exists(self.shortcut_path):
            error_msg = f"找不到浏览器快捷方式: {self.shortcut_path}"
            logger.error(error_msg)
            return {"success": False, "message": error_msg}
            
        if not os.path.exists(video_path):
            error_msg = f"找不到视频文件: {video_path}"
            logger.error(error_msg)
            return {"success": False, "message": error_msg}
        
        try:
            logger.info("[Step 1] 启动 Chromium 并接管...")
            os.startfile(self.shortcut_path)
            time.sleep(5)

            if not self._force_focus_Chromium():
                return {"success": False, "message": f"无法接管 {self.account_name} 的浏览器窗口"}
            
            logger.info("[Step 1.5] 强制导航至创作者上传后台...")
            pyautogui.hotkey('alt', 'd')
            time.sleep(0.5)
            pyautogui.press('backspace') 
            time.sleep(0.2)
            pyperclip.copy(self.upload_url)
            time.sleep(0.5)
            pyautogui.hotkey('ctrl', 'v')
            time.sleep(0.5)
            pyautogui.press('enter')
            
            logger.info("  [等待] 页面加载及渲染，休眠 5 秒...")
            time.sleep(5) 
            
            if self._detect_verification_code():
                 return {"success": False, "captcha_skipped": True, "message": "遭遇登录拦截，已战术跳过"}
            
            logger.info("[Step 2] 点击屏幕中央“上传视频”区域...")
            active_win = gw.getActiveWindow()
            if active_win:
                center_x = active_win.left + (active_win.width // 2)
                center_y = active_win.top + (active_win.height // 2)
                pyautogui.moveTo(center_x, center_y, duration=0.3)
                pyautogui.click()
                logger.info(f"  [完成] 物理点击坐标: ({center_x}, {center_y})")
            else:
                logger.warning("  [警告] 无法获取活动窗口，尝试盲点屏幕中央...")
                pyautogui.click(960, 540) 
            
            logger.info("[Step 3] 接管文件弹窗并装填...")
            self._handle_file_dialog(video_path)
            
            logger.info("[Step 4] 启动雷达主动监控...")
            self._wait_for_upload_success()
            
            logger.info("[Step 4.5] 填入标题与话题...")
            self._fill_title_and_tags(title, tags)
            
            logger.info("[Step 5] 唤醒封面弹窗...")
            js_open_cover = '_javascript:var el=Array.from(document.querySelectorAll("div, span")).find(e=>e.innerText==="选择封面" && e.children.length===0); if(!el){el=Array.from(document.querySelectorAll("div")).find(e=>e.innerText.includes("选择封面") && e.innerText.length<10);} if(el){el.click();el.dispatchEvent(new MouseEvent("click",{bubbles:true}));}'
            self._inject_js_to_browser(js_open_cover, "点击选择封面")
            time.sleep(3)
            
            logger.info("[Step 5.5] 确认封面...")
            js_confirm = '_javascript:var btn=Array.from(document.querySelectorAll("button")).find(e=>e.innerText.includes("完成")&&e.offsetWidth>0);if(btn){btn.click();btn.dispatchEvent(new MouseEvent("click",{bubbles:true}));}'
            self._inject_js_to_browser(js_confirm, "点击完成按钮")
            time.sleep(2)
            
            logger.info("[Step 6] 最终战役：点击发布...")
            js_publish = '_javascript:window.scrollTo(0,99999);setTimeout(function(){var btn=Array.from(document.querySelectorAll("button")).find(e=>e.innerText.trim()==="发布"&&e.offsetWidth>0&&!e.disabled);if(btn){btn.click();btn.dispatchEvent(new MouseEvent("click",{bubbles:true}));}},1500);'
            self._inject_js_to_browser(js_publish, "点击发布按钮")

            time.sleep(2)
            
            if self._detect_verification_code():
                 return {"success": False, "captcha_skipped": True, "message": "遭遇发布短信验证，已战术跳过"}

            time.sleep(5)
            
            # 【核心恢复】矩阵跑量必须清理战场！
            logger.info(f"[清理战场] 任务完成，正在关闭 {self.account_name} 的浏览器释放资源...")
            os.system(f'taskkill /F /FI "WINDOWTITLE eq *Chromium*" >nul 2>&1')

            logger.info(f"========== {self.account_name} 任务圆满结束 ==========\n")
            return {"success": True, "message": f"{self.account_name} 发布成功"}
            
        except Exception as e:
            logger.error(f"[致命错误] 执行器抛出异常: {str(e)}", exc_info=True)
            os.system(f'taskkill /F /FI "WINDOWTITLE eq *Chromium*" >nul 2>&1')
            return {"success": False, "message": f"执行器抛出异常: {str(e)}"}
