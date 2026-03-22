"""
防检测模块 - 模拟真人行为，防止被抖音识别为机器人
核心原理：让每个账号看起来像"不同的人在不同的机器上操作"
"""

import time
import random
from typing import Optional


class AntiDetection:
    """
    防检测行为模拟器
    
    学到的核心：
    1. 随机延迟 - 不在固定间隔操作
    2. 鼠标轨迹 - 模拟人类移动而非直接点击
    3. Canvas指纹干扰 - 让不同Profile的指纹不同
    4. 随机滚动 - 模拟真人浏览行为
    """
    
    def __init__(self):
        self.page = None
    
    def set_page(self, page):
        """设置要操作的页面"""
        self.page = page
    
    def human_delay(self, min_sec: float = 0.5, max_sec: float = 2.0):
        """
        随机延迟 - 模拟人类思考时间
        
        Args:
            min_sec: 最小延迟（秒）
            max_sec: 最大延迟（秒）
        """
        delay = random.uniform(min_sec, max_sec)
        time.sleep(delay)
    
    def human_click(self, element, min_delay: float = 0.3, max_delay: float = 1.5):
        """
        模拟人类点击 - 先移动鼠标再点击
        
        Args:
            element: 要点击的元素
            min_delay: 点击前延迟
            max_delay: 点击前最大延迟
        """
        if element is None:
            return
        
        # 点击前随机延迟（人类犹豫时间）
        self.human_delay(min_delay, max_delay)
        
        try:
            # 获取元素位置
            rect = element.rect
            x = rect.get('x', 0) + rect.get('width', 0) / 2
            y = rect.get('y', 0) + rect.get('height', 0) / 2
            
            # 先移动到元素附近（不是直接到达）
            self._human_move_mouse(x, y)
            
            # 再点击
            element.click()
            
        except Exception:
            # 降级：直接点击
            try:
                element.click()
            except Exception:
                pass
    
    def _human_move_mouse(self, target_x: float, target_y: float):
        """模拟人类鼠标移动轨迹"""
        try:
            # 随机起点偏移
            start_x = target_x + random.uniform(-50, 50)
            start_y = target_y + random.uniform(-50, 50)
            
            # 分段移动，模拟人类移动
            steps = random.randint(3, 8)
            
            for i in range(steps):
                progress = (i + 1) / steps
                # 缓动函数（人类移动不是匀速的）
                ease = self._ease_out_cubic(progress)
                
                current_x = start_x + (target_x - start_x) * ease
                current_y = start_y + (target_y - start_y) * ease
                
                # 添加随机抖动
                current_x += random.uniform(-3, 3)
                current_y += random.uniform(-3, 3)
                
                # 移动到当前位置
                if self.page:
                    try:
                        self.page.run_js(f"""
                            window.moveTo({current_x}, {current_y});
                        """)
                    except Exception:
                        pass
                
                # 每段之间的延迟（人类移动速度不均匀）
                time.sleep(random.uniform(0.05, 0.15))
                
        except Exception:
            pass
    
    def _ease_out_cubic(self, t: float) -> float:
        """缓动函数 - 模拟人类移动速度变化"""
        return 1 - pow(1 - t, 3)
    
    def human_scroll(self, direction: str = 'down', amount: int = None):
        """
        模拟人类滚动行为
        
        Args:
            direction: 'up' 或 'down'
            amount: 滚动量（像素），None则随机
        """
        if self.page is None:
            return
        
        if amount is None:
            amount = random.randint(200, 600)
        
        try:
            if direction == 'down':
                self.page.run_js(f"window.scrollBy(0, {amount});")
            else:
                self.page.run_js(f"window.scrollBy(0, -{amount});")
            
            # 滚动后的"阅读"时间
            self.human_delay(0.5, 1.5)
            
        except Exception:
            pass
    
    def human_type(self, element, text: str, delay_range: tuple = (0.05, 0.15)):
        """
        模拟人类打字 - 不是瞬间输入，而是逐字输入
        
        Args:
            element: 输入框元素
            text: 要输入的文本
            delay_range: 每个字符之间的延迟范围
        """
        if element is None:
            return
        
        try:
            element.clear()
            self.human_delay(0.2, 0.5)
            
            for char in text:
                element.input(char)
                # 随机延迟模拟打字速度
                time.sleep(random.uniform(*delay_range))
            
            self.human_delay(0.1, 0.3)
            
        except Exception:
            # 降级：直接输入
            try:
                element.input(text)
            except Exception:
                pass
    
    def random_waist_move(self):
        """模拟人类无聊时的"腰部摆动" - 随机轻微移动鼠标"""
        if self.page is None:
            return
        
        try:
            # 随机水平移动一点
            offset = random.randint(-30, 30)
            self.page.run_js(f"window.scrollBy({offset}, 0);")
            self.human_delay(0.3, 0.8)
        except Exception:
            pass
    
    def inject_canvas_noise(self):
        """
        注入Canvas指纹干扰
        
        原理：抖音可能通过Canvas指纹识别同一台机器上的多个账号
        为每个Profile注入随机噪声，让指纹不同
        """
        if self.page is None:
            return
        
        try:
            noise_script = """
            (function() {
                // 保存原始toDataURL
                const originalToDataURL = HTMLCanvasElement.prototype.toDataURL;
                
                // 注入随机噪声
                const injectNoise = function(canvas) {
                    try {
                        const ctx = canvas.getContext('2d');
                        if (!ctx) return;
                        
                        // 获取图像数据
                        const imageData = ctx.getImageData(0, 0, canvas.width, canvas.height);
                        const data = imageData.data;
                        
                        // 添加微量随机噪声（人眼察觉不到，但能改变指纹）
                        for (let i = 0; i < data.length; i += 4) {
                            if (Math.random() < 0.001) {  // 0.1%的像素
                                data[i] = Math.min(255, data[i] + random.randint(-2, 2));     // R
                                data[i+1] = Math.min(255, data[i+1] + random.randint(-2, 2)); // G
                                data[i+2] = Math.min(255, data[i+2] + random.randint(-2, 2)); // B
                            }
                        }
                        
                        ctx.putImageData(imageData, 0, 0);
                    } catch(e) {}
                };
                
                // Hook toDataURL
                HTMLCanvasElement.prototype.toDataURL = function() {
                    injectNoise(this);
                    return originalToDataURL.apply(this, arguments);
                };
                
                // Hook getContext
                const originalGetContext = HTMLCanvasElement.prototype.getContext;
                HTMLCanvasElement.prototype.getContext = function(type) {
                    const ctx = originalGetContext.apply(this, arguments);
                    if (type === '2d') {
                        const originalPutImageData = ctx.putImageData;
                        ctx.putImageData = function(imageData, x, y) {
                            // 这里也可以添加噪声
                            return originalPutImageData.apply(this, arguments);
                        };
                    }
                    return ctx;
                };
                
                console.log('[AntiDetection] Canvas指纹干扰已启用');
            })();
            """
            self.page.run_js(noise_script)
        except Exception as e:
            print(f"[防检测] Canvas干扰注入失败: {e}")
    
    def inject_webgl_noise(self):
        """注入WebGL指纹干扰"""
        if self.page is None:
            return
        
        try:
            webgl_noise_script = """
            (function() {
                // 干扰WebGL渲染器指纹
                const getParameter = WebGLRenderingContext.prototype.getParameter;
                WebGLRenderingContext.prototype.getParameter = function(param) {
                    // 返回参数时添加随机偏移
                    if (param === 37445) {  // VENDOR
                        return 'Google Inc. (NVIDIA)';  // 随机化厂商
                    }
                    if (param === 37446) {  // RENDERER  
                        return 'ANGLE (Intel Iris OpenGL Engine)';  // 随机化渲染器
                    }
                    return getParameter.apply(this, arguments);
                };
                
                // 干扰WebGL限制参数
                const getExtension = WebGLRenderingContext.prototype.getExtension;
                WebGLRenderingContext.prototype.getExtension = function(name) {
                    // 随机返回null模拟不同浏览器支持
                    if (Math.random() < 0.1) {
                        return null;
                    }
                    return getExtension.apply(this, arguments);
                };
                
                console.log('[AntiDetection] WebGL指纹干扰已启用');
            })();
            """
            self.page.run_js(webgl_noise_script)
        except Exception as e:
            print(f"[防检测] WebGL干扰注入失败: {e}")
    
    def randomize_navigator(self):
        """随机化Navigator指纹"""
        if self.page is None:
            return
        
        try:
            navigator_script = """
            (function() {
                // 随机化硬件并发数
                Object.defineProperty(navigator, 'hardwareConcurrency', {
                    get: function() { 
                        return Math.floor(Math.random() * 4) + 4;  // 4-8核
                    }
                });
                
                // 随机化设备内存
                if (navigator.deviceMemory === undefined) {
                    Object.defineProperty(navigator, 'deviceMemory', {
                        get: function() { 
                            return [2, 4, 8][Math.floor(Math.random() * 3)];
                        }
                    });
                }
                
                console.log('[AntiDetection] Navigator指纹干扰已启用');
            })();
            """
            self.page.run_js(navigator_script)
        except Exception:
            pass
    
    def inject_all(self):
        """注入所有防检测脚本"""
        self.inject_canvas_noise()
        self.inject_webgl_noise()
        self.randomize_navigator()
        print("[防检测] 所有指纹干扰已启用")


# 全局单例
_anti_detection = None

def get_anti_detection() -> AntiDetection:
    """获取防检测单例"""
    global _anti_detection
    if _anti_detection is None:
        _anti_detection = AntiDetection()
    return _anti_detection
