# JavaScript注入技术文档

## 概述

通过浏览器地址栏执行JavaScript代码，直接操作DOM元素，绕过传统坐标点击的局限性。

## 核心原理

浏览器地址栏可以执行 `javascript:` 协议的URL，但会拦截直接粘贴以 `javascript:` 开头的字符串。

**解决方案**：分两步绕过
1. 先输入字母 `j`
2. 再粘贴剩余代码 `avascript:document.querySelector(...)`

## 基础测试脚本

```python
import pyautogui
import pyperclip
import time

def inject_js_to_browser():
    print("准备注入JS，请在3秒内确保浏览器处于激活状态...")
    time.sleep(3)
    
    # 1. 聚焦地址栏 (Alt+D 比 Ctrl+L 更稳定)
    print("聚焦地址栏...")
    pyautogui.hotkey('alt', 'd')
    time.sleep(0.5)
    
    # 2. 清空地址栏
    pyautogui.hotkey('ctrl', 'a')
    time.sleep(0.1)
    
    # 3. 先输入字母 j（绕过浏览器拦截）
    print("输入字母 j...")
    pyautogui.write('j')
    time.sleep(0.2)
    
    # 4. 复制JS代码到剪贴板（不含开头的j）
    js_code = "avascript:alert('JS注入成功！');"
    print("复制JS代码到剪贴板...")
    pyperclip.copy(js_code)
    time.sleep(0.5)  # 必须等待剪贴板同步
    
    # 5. 粘贴代码
    print("粘贴代码...")
    pyautogui.hotkey('ctrl', 'v')
    time.sleep(0.5)
    
    # 6. 按Enter执行
    print("执行回车...")
    pyautogui.press('enter')

if __name__ == "__main__":
    inject_js_to_browser()
```

## 点击元素

```python
def click_element_by_selector(selector: str):
    """通过CSS选择器点击元素"""
    # 构造JS代码
    js_code = f"avascript:document.querySelector('{selector}').click();"
    
    # 聚焦地址栏
    pyautogui.hotkey('alt', 'd')
    time.sleep(0.5)
    pyautogui.hotkey('ctrl', 'a')
    time.sleep(0.1)
    
    # 分两步输入
    pyautogui.write('j')
    time.sleep(0.2)
    
    pyperclip.copy(js_code)
    time.sleep(0.5)
    
    pyautogui.hotkey('ctrl', 'v')
    time.sleep(0.5)
    
    pyautogui.press('enter')

# 使用示例
click_element_by_selector('button[class*="container-drag-btn"]')
```

## 常用选择器模板

### 抖音创作者平台

| 元素 | CSS选择器 | 说明 |
|------|---------|------|
| 上传视频按钮 | `button[class*="container-drag-btn"]` | 视频上传 |
| 发布按钮 | `button[class*="publish"]` | 发布视频 |
| 封面确认 | `button.semi-button.semi-button-primary` | 确认按钮 |

### 通用选择器

```css
/* 按文本内容 */
*:contains("发布")

/* 按class模糊匹配 */
button[class*="publish"]
button[class*="upload"]
div[class*="cover"]

/* 按属性 */
input[type="file"]
button[type="submit"]

/* 组合选择 */
button[class*="publish"][class*="primary"]
```

## 高级JS操作

### 获取元素文本
```javascript
avascript:alert(document.querySelector('.title').innerText);
```

### 设置输入框值
```javascript
avascript:document.querySelector('input').value='Hello';
```

### 滚动到元素
```javascript
avascript:document.querySelector('.target').scrollIntoView();
```

### 执行多个操作
```javascript
avascript:(function(){
    document.querySelector('.btn1').click();
    document.querySelector('.btn2').click();
})();
```

## 注意事项

1. **哈希值问题**：抖音页面的class名包含哈希值（如 `-k6XmB4`），使用模糊匹配更稳定
   - ❌ `button.container-drag-btn-k6XmB4` （会变）
   - ✅ `button[class*="container-drag-btn"]` （稳定）

2. **系统弹窗**：JS无法操作Windows系统级弹窗（如文件选择对话框）

3. **剪贴板同步**：复制到剪贴板后必须等待 0.5 秒

4. **地址栏焦点**：使用 `Alt+D` 比 `Ctrl+L` 更可靠

## 文件路径

- 测试脚本：`C:\Users\Administrator\Documents\js_inject_publisher.py`
- 完整项目：`C:\Users\wen\0316项目-抖音矩阵-开发者版\js_inject_publisher.py`

## 完整视频上传流程（测试成功）

```python
import pyautogui
import pyperclip
import subprocess
import time
import ctypes


def handle_file_dialog(video_path: str):
    """
    处理Windows原生文件对话框
    """
    # 1. 强制等待2秒，确保对话框完全弹出
    time.sleep(2.0)
    
    # 2. 装填路径到剪贴板
    pyperclip.copy(video_path)
    time.sleep(0.5)  # 剪贴板同步
    
    # 3. 粘贴路径
    pyautogui.hotkey('ctrl', 'v')
    time.sleep(0.5)
    
    # 4. 确认击发
    time.sleep(0.5)
    pyautogui.press('enter')


def click_upload_button():
    """
    点击上传按钮（页面中央）
    """
    pyautogui.click(960, 540)
    time.sleep(1)


def open_browser():
    """
    打开浏览器并导航到上传页面
    """
    shortcut_path = r"C:\Users\wen\0316项目-抖音矩阵-开发者版\快捷方式\1854 - Chromium.lnk"
    
    subprocess.Popen(['cmd', '/c', 'start', '', shortcut_path], shell=True)
    time.sleep(5)
    
    # 激活窗口
    user32 = ctypes.windll.user32
    user32.ShowWindow(user32.GetForegroundWindow(), 9)
    time.sleep(1)
    
    # 导航
    pyautogui.hotkey('alt', 'd')
    time.sleep(0.5)
    pyautogui.hotkey('ctrl', 'a')
    time.sleep(0.1)
    
    url = "https://creator.douyin.com/creator-micro/content/upload"
    pyperclip.copy(url)
    time.sleep(0.2)
    pyautogui.hotkey('ctrl', 'v')
    time.sleep(0.2)
    
    pyautogui.press('enter')
    time.sleep(8)  # 等待页面加载


def main():
    video_path = r"C:\Users\wen\0316项目-抖音矩阵-开发者版\uploads\cosmetics_video1.mp4"
    
    open_browser()           # 步骤1: 打开浏览器
    click_upload_button()   # 步骤2: 点击上传按钮
    handle_file_dialog(video_path)  # 步骤3: 处理文件对话框


if __name__ == "__main__":
    main()
```

## Windows文件对话框操作要点

| 步骤 | 操作 | 等待时间 |
|------|------|---------|
| 1 | 等待对话框弹出 | 2.0秒 |
| 2 | 复制路径到剪贴板 | 0.5秒 |
| 3 | Ctrl+V粘贴 | 0.5秒 |
| 4 | 按Enter打开 | 0.5秒 |

**关键点**：
- 必须等待2秒让Windows对话框完全弹出
- 输入路径后直接回车 = 点击"打开"按钮
- 不要使用Tab键导航

## 更新日志

| 日期 | 内容 |
|------|------|
| 2026-03-21 | 首次验证JS注入技术成功 |
| 2026-03-21 | 文件上传流程测试成功（完整流程） |
