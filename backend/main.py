"""
中军帐 - FastAPI 后端 (完整版)
抖音短视频矩阵批量生成系统
"""

import os
import sys
import json
import uuid
import sqlite3
import asyncio
import aiohttp
import shutil
import time
import platform
import subprocess
import threading
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional
import edge_tts

from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

# UTF-8编码支持
if sys.platform == "win32":
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8")

# ============== 配置 ==============
BASE_DIR = Path(__file__).parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"
UPLOAD_DIR = BASE_DIR / "uploads"
OUTPUT_DIR = BASE_DIR / "output"
LOG_DIR = BASE_DIR / "logs"
DB_PATH = BASE_DIR / "worker" / "queue.db"
VIDEO_MODULE_DIR = BASE_DIR / "护肤品"
DOUYIN_DB_PATH = BASE_DIR / "douyin_accounts.db"
SHORTCUTS_DIR = BASE_DIR / "快捷方式"

# 确保目录存在
UPLOAD_DIR.mkdir(exist_ok=True)
OUTPUT_DIR.mkdir(exist_ok=True)
LOG_DIR.mkdir(exist_ok=True)

# ============== TTS 语音列表 ==============
TTS_VOICES = {
    # === 大陆中文音色 ===
    "zh-CN-XiaoxiaoNeural": "晓晓 (女声-温柔)",
    "zh-CN-XiaoyiNeural": "晓伊 (女声-活泼)",
    "zh-CN-YunjianNeural": "云健 (男声-活力)",
    "zh-CN-YunxiNeural": "云希 (男声-自然)",
    "zh-CN-YunxiaNeural": "云夏 (男声-年轻)",
    "zh-CN-YunyangNeural": "云扬 (男声-专业)",
    "zh-CN-liaoning-XiaobeiNeural": "小北 (东北女声)",
    "zh-CN-shaanxi-XiaoniNeural": "小妮 (陕西女声)",
    # === 粤语音色 ===
    "zh-HK-HiuGaaiNeural": "晓佳 (粤语女声)",
    "zh-HK-HiuMaanNeural": "晓敏 (粤语女声)",
    "zh-HK-WanLungNeural": "云龙 (粤语男声)",
    # === 台湾国语音色 ===
    "zh-TW-HsiaoChenNeural": "小珍 (台湾女声)",
    "zh-TW-HsiaoYuNeural": "小雨 (台湾女声)",
    "zh-TW-YunJheNeural": "云哲 (台湾男声)",
}

# ============== 发布进度管理 ==============
import threading

# 内存中的进度存储 (线程安全)
_publish_progress = {}
_progress_lock = threading.Lock()

def update_publish_progress(task_id: str, current: int, total: int, status: str = "publishing", message: str = ""):
    """更新发布进度"""
    with _progress_lock:
        _publish_progress[task_id] = {
            "current": current,
            "total": total,
            "status": status,  # publishing, completed, failed
            "message": message,
            "updated_at": datetime.now().isoformat()
        }

def get_publish_progress(task_id: str):
    """获取发布进度"""
    with _progress_lock:
        return _publish_progress.get(task_id, None)

def clear_publish_progress(task_id: str):
    """清除发布进度"""
    with _progress_lock:
        if task_id in _publish_progress:
            del _publish_progress[task_id]

# ============== 核心功能：精准登录检测 ==============

def check_douyin_login_status(chrome_profile_path: str) -> bool:
    """精准检测抖音登录状态"""
    if not chrome_profile_path:
        return False

    profile_path = os.path.expanduser(chrome_profile_path)
    if not os.path.exists(profile_path):
        return False

    paths_to_try = [
        os.path.join(profile_path, "Network", "Cookies"),
        os.path.join(profile_path, "Cookies"),
        os.path.join(profile_path, "Default", "Network", "Cookies"),
        os.path.join(profile_path, "Default", "Cookies"),
    ]
    
    cookie_file = None
    for p in paths_to_try:
        if os.path.exists(p):
            cookie_file = p
            break
    
    if not cookie_file:
        return False

    temp_db = LOG_DIR / f"temp_chk_{uuid.uuid4().hex[:4]}.db"
    
    try:
        shutil.copy2(str(cookie_file), str(temp_db))
        conn = sqlite3.connect(str(temp_db))
        cursor = conn.cursor()
        
        cursor.execute("SELECT COUNT(*) FROM cookies WHERE host_key LIKE '%douyin.com%' AND (name = 'sessionid' OR name = 'sessionid_ss')")
        
        count = cursor.fetchone()[0]
        conn.close()
        return count > 0
    except Exception as e:
        print(f"账号 {chrome_profile_path} 检测出错: {e}")
        return False
    finally:
        if temp_db.exists():
            try: os.remove(str(temp_db))
            except: pass

# ============== 数据库 & 初始化 ==============

def init_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.execute("CREATE TABLE IF NOT EXISTS task_queue (id INTEGER PRIMARY KEY AUTOINCREMENT, task_id TEXT UNIQUE, task_config TEXT, status TEXT DEFAULT 'pending', created_at TEXT)")
    conn.commit()
    conn.close()

def init_douyin_db():
    """初始化抖音账号数据库"""
    conn = sqlite3.connect(str(DOUYIN_DB_PATH))
    conn.execute("""CREATE TABLE IF NOT EXISTS douyin_accounts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        account_name TEXT NOT NULL,
        account_id TEXT,
        created_at TEXT NOT NULL,
        chrome_profile_path TEXT,
        folder_name TEXT
    )""")
    # 添加缺失的字段
    try:
        conn.execute("ALTER TABLE douyin_accounts ADD COLUMN chrome_profile_path TEXT")
    except:
        pass
    try:
        conn.execute("ALTER TABLE douyin_accounts ADD COLUMN folder_name TEXT")
    except:
        pass
    conn.commit()
    conn.close()

# ============== Worker 进程管理 ==============

_worker_process = None

def start_worker_background():
    """在后台启动 Worker 进程"""
    global _worker_process
    
    if _worker_process is None or _worker_process.poll() is not None:
        try:
            worker_script = BASE_DIR / "worker" / "video_worker.py"
            if worker_script.exists():
                python_path = sys.executable
                if sys.platform == "win32":
                    _worker_process = subprocess.Popen(
                        [python_path, str(worker_script)],
                        cwd=str(BASE_DIR),
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        creationflags=subprocess.CREATE_NO_WINDOW
                    )
                else:
                    _worker_process = subprocess.Popen(
                        [python_path, str(worker_script)],
                        cwd=str(BASE_DIR),
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL
                    )
                print(f"Worker started (PID: {_worker_process.pid})")
        except Exception as e:
            print(f"Worker start failed: {e}")

def check_worker_running() -> bool:
    """检查 Worker 是否在运行"""
    global _worker_process
    if _worker_process is None:
        return False
    return _worker_process.poll() is None

# ============== FastAPI 应用 ==============
app = FastAPI(title="中军帐 - 完整版")

app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

app.mount("/output", StaticFiles(directory=str(OUTPUT_DIR)), name="output")
app.mount("/logs", StaticFiles(directory=str(LOG_DIR)), name="logs")

@app.get("/", response_class=HTMLResponse)
async def index():
    index_file = FRONTEND_DIR / "index.html"
    return index_file.read_text(encoding="utf-8") if index_file.exists() else "<h1>Frontend not found</h1>"

# ============== 基础 API ==============

@app.get("/api/voices")
async def get_voices():
    """获取 TTS 语音列表"""
    return {"voices": TTS_VOICES}

@app.get("/api/tasks")
async def get_tasks():
    """获取所有任务"""
    try:
        conn = sqlite3.connect(str(DB_PATH))
        cursor = conn.execute("SELECT task_id, task_config, status FROM task_queue")
        tasks = []
        for t_id, cfg_json, status in cursor.fetchall():
            try:
                cfg = json.loads(cfg_json)
                tasks.append({
                    "task_id": t_id,
                    "status": status,
                    "title": cfg.get("title"),
                    "created_at": cfg.get("created_at"),
                    "progress": cfg.get("progress")
                })
            except: pass
        conn.close()
        return {"tasks": tasks}
    except Exception as e:
        print(f"获取任务失败: {e}")
        return {"tasks": []}

@app.get("/api/task/{task_id}")
async def get_task(task_id: str):
    """获取单个任务"""
    conn = sqlite3.connect(str(DB_PATH))
    cursor = conn.execute("SELECT task_config, status FROM task_queue WHERE task_id = ?", (task_id,))
    row = cursor.fetchone()
    conn.close()
    if row:
        config = json.loads(row[0])
        config["status"] = row[1]
        return {"task": config}
    raise HTTPException(status_code=404, detail="任务不存在")

@app.delete("/api/task/{task_id}")
async def delete_task(task_id: str):
    """删除任务"""
    conn = sqlite3.connect(str(DB_PATH))
    conn.execute("DELETE FROM task_queue WHERE task_id = ?", (task_id,))
    conn.commit()
    conn.close()
    return {"message": "任务已删除"}

@app.get("/api/outputs")
async def get_outputs(task_id: str):
    """获取任务输出视频"""
    conn = sqlite3.connect(str(DB_PATH))
    cursor = conn.execute("SELECT task_config FROM task_queue WHERE task_id = ?", (task_id,))
    row = cursor.fetchone()
    conn.close()
    
    if not row:
        raise HTTPException(status_code=404, detail="任务不存在")
    
    config = json.loads(row[0])
    output_dir = config.get("output_dir")
    
    if not output_dir or not os.path.exists(output_dir):
        return {"videos": []}
    
    videos = []
    for f in sorted(os.listdir(output_dir)):
        if f.endswith(".mp4") and f.startswith("final_video_"):
            task_dir = os.path.basename(output_dir)
            videos.append({"name": f, "url": f"/output/{task_dir}/{f}"})
    
    return {"videos": videos}

# ============== 任务提交 API ==============

@app.post("/api/submit")
async def submit_task(
    title: str = Form(...),
    banner: str = Form(""),
    output_count: int = Form(...),
    use_tts: bool = Form(False),
    tts_voice: str = Form("zh-CN-XiaoxiaoNeural"),
    subtitles: str = Form("[]"),
    videos: List[UploadFile] = File([]),
):
    """提交视频生成任务"""
    task_id = uuid.uuid4().hex[:8]
    created_at = datetime.now().strftime("%Y%m%d_%H%M%S")
    
    # 保存上传视频
    input_videos = []
    for i, video in enumerate(videos):
        if video.filename:
            ext = os.path.splitext(video.filename)[1]
            save_path = UPLOAD_DIR / f"{task_id}_{i}{ext}"
            content = await video.read()
            save_path.write_bytes(content)
            input_videos.append(str(save_path))
    
    # 解析字幕
    try:
        subtitle_list = json.loads(subtitles)
    except:
        subtitle_list = [subtitles] if subtitles else []
    
    while len(subtitle_list) < output_count:
        subtitle_list.append(subtitle_list[0] if subtitle_list else "")
    
    # 任务配置
    config = {
        "task_id": task_id,
        "title": title,
        "banner": banner,
        "output_count": output_count,
        "input_videos": input_videos,
        "output_dir": str(OUTPUT_DIR / f"{task_id}_{created_at}"),
        "created_at": created_at,
        "status": "pending",
        "use_tts": use_tts,
        "tts_voice": tts_voice,
        "subtitles": subtitle_list[:output_count],
    }
    
    # 保存到数据库
    conn = sqlite3.connect(str(DB_PATH))
    conn.execute(
        "INSERT INTO task_queue (task_id, task_config, status, created_at) VALUES (?, ?, ?, ?)",
        (task_id, json.dumps(config, ensure_ascii=False), "pending", created_at),
    )
    conn.commit()
    conn.close()
    
    print(f"Task submitted: {task_id} - {title}")
    
    return {"task_id": task_id, "status": "pending", "message": "任务已提交"}

@app.post("/api/preview-tts")
async def preview_tts(text: str = Form(...), voice: str = Form("zh-CN-XiaoxiaoNeural")):
    """生成 TTS 预览"""
    try:
        audio_file = LOG_DIR / f"preview_{uuid.uuid4().hex}.mp3"
        communicate = edge_tts.Communicate(text, voice)
        await communicate.save(str(audio_file))
        return {"audio_url": f"/logs/{audio_file.name}", "message": "生成成功"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"TTS生成失败: {str(e)}")

# ============== 服务状态 API ==============

@app.get("/api/server/status")
async def get_server_status():
    """获取后端和 Worker 状态"""
    worker_status = "running" if check_worker_running() else "stopped"
    return JSONResponse(content={
        "backend": "running",
        "worker": worker_status
    })

@app.post("/api/server/shutdown")
async def shutdown_server():
    """关闭所有相关进程"""
    def kill_process_on_port(port: int):
        if sys.platform == "win32":
            try:
                result = subprocess.run(
                    f'netstat -ano | findstr :{port}',
                    shell=True, capture_output=True, text=True
                )
                lines = result.stdout.strip().split('\n')
                for line in lines:
                    if 'LISTENING' in line:
                        parts = line.split()
                        for i, part in enumerate(parts):
                            if part == 'LISTENING' and i > 0:
                                pid = parts[i + 1].strip()
                                subprocess.run(f'taskkill /F /PID {pid}', shell=True)
                                return True
            except: pass
        return False
    
    killed = []
    if sys.platform == "win32":
        kill_process_on_port(8000)
        try:
            subprocess.run('taskkill /F /FI "WINDOWTITLE eq *video_worker*"', shell=True, capture_output=True)
            killed.append("video_worker")
        except: pass
        try:
            subprocess.run('taskkill /F /FI "IMAGENAME eq pythonw.exe"', shell=True, capture_output=True)
            killed.append("pythonw.exe")
        except: pass
    
    return JSONResponse(content={"success": True, "message": "所有服务进程已关闭", "killed": killed})

# ============== 抖音账号管理 API ==============

@app.get("/api/douyin/accounts/status")
async def get_accounts_with_status():
    """获取所有账号及其精准状态"""
    try:
        if not DOUYIN_DB_PATH.exists():
            return []
        
        conn = sqlite3.connect(str(DOUYIN_DB_PATH))
        cursor = conn.execute("SELECT id, account_name, account_id, created_at, chrome_profile_path, folder_name FROM douyin_accounts ORDER BY id DESC")
        accounts = []
        for row in cursor.fetchall():
            path = row[4] or ""
            try:
                is_logged = check_douyin_login_status(path)
            except:
                is_logged = False
            accounts.append({
                "id": row[0],
                "account_name": row[1],
                "account_id": row[2],
                "created_at": row[3],
                "chrome_profile_path": path,
                "folder_name": row[5] or "",
                "is_logged_in": is_logged,
            })
        conn.close()
        return accounts
    except Exception as e:
        print(f"获取列表失败: {e}")
        return []

@app.get("/api/douyin/accounts")
async def get_douyin_accounts():
    """获取抖音账号列表"""
    conn = sqlite3.connect(str(DOUYIN_DB_PATH))
    cursor = conn.execute("SELECT id, account_name, account_id, created_at, chrome_profile_path, folder_name FROM douyin_accounts ORDER BY id DESC")
    accounts = [{
        "id": row[0],
        "account_name": row[1],
        "account_id": row[2],
        "created_at": row[3],
        "chrome_profile_path": row[4] or "",
        "folder_name": row[5] or "",
    } for row in cursor.fetchall()]
    conn.close()
    return accounts

@app.post("/api/douyin/accounts")
async def save_douyin_account(
    account_name: str = Form(...),
    account_id: str = Form(""),
    chrome_profile_path: str = Form(""),
    folder_name: str = Form(""),
):
    """保存抖音账号"""
    conn = sqlite3.connect(str(DOUYIN_DB_PATH))
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn.execute(
        "INSERT INTO douyin_accounts (account_name, account_id, created_at, chrome_profile_path, folder_name) VALUES (?, ?, ?, ?, ?)",
        (account_name, account_id, now, chrome_profile_path, folder_name),
    )
    conn.commit()
    cursor = conn.execute("SELECT last_insert_rowid()")
    new_id = cursor.fetchone()[0]
    conn.close()
    return {"id": new_id, "account_name": account_name}

@app.delete("/api/douyin/accounts/{account_id}")
async def delete_douyin_account(account_id: int):
    """删除抖音账号"""
    conn = sqlite3.connect(str(DOUYIN_DB_PATH))
    conn.execute("DELETE FROM douyin_accounts WHERE id = ?", (account_id,))
    conn.commit()
    conn.close()
    return {"message": "抖音号已删除"}

# ============== Chrome Profile 扫描 API ==============

@app.get("/api/douyin/scan-profiles")
async def scan_chrome_profiles():
    """扫描系统中可用的 Chrome Profile"""
    try:
        sys.path.insert(0, str(BASE_DIR))
        from chrome_manager import scan_all_profiles
        profiles = scan_all_profiles()
        return {"profiles": profiles}
    except Exception as e:
        return {"profiles": [], "error": str(e)}

@app.post("/api/douyin/open-login")
async def open_login_browser(
    account_name: str = Form(...),
    profile_name: str = Form(""),
    use_existing: bool = Form(False),
    source_profile: str = Form("")
):
    """打开浏览器进行登录"""
    try:
        sys.path.insert(0, str(BASE_DIR))
        from chrome_manager import start_chrome_safe, PROFILES_BASE
        
        if use_existing and source_profile:
            profile_path = source_profile
        else:
            profile_name = profile_name or account_name
            profile_path = str(PROFILES_BASE / profile_name)
        
        success = start_chrome_safe(profile_path)
        
        if success:
            return {"success": True, "message": "浏览器已打开，请在抖音创作者平台扫码登录", "profile_path": profile_path}
        else:
            return {"error": "无法启动 Chrome 浏览器"}
    except Exception as e:
        return {"error": str(e)}

# ============== 【核心重构：全新视频发布 API】 ==============

@app.post("/api/publish")
async def publish_videos(request: Request):
    """批量发布视频到抖音 (已重构接入 RPA_Publisher)"""
    try:
        body = await request.json()
        task_id = body.get("task_id")
        videos = body.get("videos", [])
        draft_mode = body.get("draft_mode", False)
        allow_download = body.get("allow_download", False)
        
        if not task_id:
            return {"error": "缺少任务ID"}
        
        if not videos:
            return {"error": "没有要发布的视频"}
        
        # 获取视频路径
        conn = sqlite3.connect(str(DB_PATH))
        cursor = conn.execute("SELECT task_config FROM task_queue WHERE task_id = ?", (task_id,))
        row = cursor.fetchone()
        conn.close()
        
        if not row:
            return {"error": "任务不存在"}
        
        task_config = json.loads(row[0])
        output_dir = task_config.get("output_dir", "")
        
        results = []
        total = len(videos)
        
        # 初始化发布进度
        update_publish_progress(task_id, 0, total, "publishing", f"开始发布，共 {total} 个视频")
        
        # 彻底移除旧版依赖，接入全新的 RPA 物理发布器
        try:
            sys.path.insert(0, str(BASE_DIR))
            from rpa_publisher import RPAPublisher
        except ImportError as e:
            update_publish_progress(task_id, 0, total, "failed", f"无法加载 RPA 发布引擎: {e}")
            return {"error": f"无法加载 RPA 发布引擎: {e}"}
        
        for idx, video in enumerate(videos):
            video_index = video.get("video_index", 0)
            account_path = video.get("account_path", "")
            title = video.get("title", "")
            hashtag = video.get("hashtag", "")
            description = video.get("description", "")
            
            video_path = os.path.join(output_dir, f"final_video_{video_index + 1}.mp4")
            
            # 检查视频是否存在
            if not os.path.exists(video_path):
                results.append({
                    "video_index": video_index,
                    "status": "failed",
                    "error": f"视频文件不存在: {video_path}"
                })
                continue
            
            # 从 accounts.json 获取账号名称
            account_name = None
            try:
                accounts_file = BASE_DIR / "profiles" / "accounts.json"
                if accounts_file.exists():
                    with open(accounts_file, 'r', encoding='utf-8') as f:
                        accounts_data = json.load(f)
                    for acc_id, acc_info in accounts_data.items():
                        if acc_info.get('profile_path') == account_path:
                            account_name = acc_info.get('name')
                            break
            except Exception as e:
                print(f"获取账号名称失败: {e}")
            
            # 兜底策略：如果没在配置文件中找到，提取路径最后的文件夹名作为账号名
            if account_name:
                display_name = account_name
            else:
                account_name = os.path.basename(account_path)
                display_name = account_name
            
            # 初始化全新 RPA 引擎
            publisher = RPAPublisher(account_name=account_name)
            
            # 更新进度：正在发送第 N 个
            update_publish_progress(task_id, idx + 1, total, "publishing", f"正在发送 {idx + 1}/{total}")
            
            try:
                # 解析前端传来的 hashtag（支持逗号或空格分隔）
                tags_list = []
                if hashtag:
                    delimiter = "," if "," in hashtag else " "
                    tags_list = [t.strip() for t in hashtag.split(delimiter) if t.strip()]
                
                # 执行终极物理发布动作
                publish_result = publisher.publish(
                    video_path=video_path,
                    title=title,
                    tags=tags_list
                )
                
                # 检查是否因验证码被跳过
                is_skipped = publish_result.get("skipped", False)
                is_captcha = publish_result.get("captcha", False)
                
                results.append({
                    "video_index": video_index,
                    "account_name": display_name,
                    "status": "skipped" if is_skipped else ("success" if publish_result.get("success") else "failed"),
                    "message": publish_result.get("message", "发布完成"),
                    "captcha_skipped": is_captcha,
                    "detail": publish_result
                })
                
            except Exception as e:
                results.append({
                    "video_index": video_index,
                    "account_name": display_name,
                    "status": "failed",
                    "error": str(e)
                })
        
        # 更新进度：发布完成
        success_count = len([r for r in results if r.get("status") == "success"])
        failed_count = len([r for r in results if r.get("status") == "failed"])
        skipped_count = len([r for r in results if r.get("status") == "skipped"])
        update_publish_progress(task_id, total, total, "completed", f"完成: {success_count}成功, {failed_count}失败, {skipped_count}跳过")
        
        return {"results": results, "message": "发布流程结束"}
        
    except Exception as e:
        import traceback
        traceback.print_exc()
        return {"error": str(e)}

@app.get("/api/publish/progress/{task_id}")
async def get_publish_progress_api(task_id: str):
    """获取发布进度 (前端轮询接口)"""
    progress = get_publish_progress(task_id)
    if progress:
        return JSONResponse(content={
            "task_id": task_id,
            "current": progress.get("current", 0),
            "total": progress.get("total", 0),
            "status": progress.get("status", "unknown"),
            "message": progress.get("message", ""),
            "progress_text": f"正在发送 {progress.get('current', 0)}/{progress.get('total', 0)}"
        })
    else:
        return JSONResponse(content={
            "task_id": task_id,
            "current": 0,
            "total": 0,
            "status": "not_found",
            "message": "未找到发布任务"
        })

@app.post("/api/douyin/publish-new")
async def publish_to_douyin(
    task_id: str = Form(...),
    video_index: int = Form(0),
    account_name: str = Form(...),
    title: str = Form(""),
    hashtag: str = Form(""),
    description: str = Form("")
):
    """开发中预留接口"""
    return {"success": False, "error": "请使用主发布接口"}


# ============== 新版账号管理与发布 API ==============

@app.get("/api/v2/accounts")
async def list_accounts_v2():
    """列出所有账号（新API）"""
    try:
        sys.path.insert(0, str(BASE_DIR))
        from account_manager import get_account_manager
        manager = get_account_manager()
        accounts = manager.list_accounts()
        return {"success": True, "accounts": accounts}
    except Exception as e:
        return {"success": False, "error": str(e)}

@app.post("/api/v2/accounts/create")
async def create_account_v2(name: str = Form(...)):
    """创建新账号"""
    try:
        sys.path.insert(0, str(BASE_DIR))
        from account_manager import get_account_manager
        manager = get_account_manager()
        result = manager.create_account(name)
        return result
    except Exception as e:
        return {"success": False, "error": str(e)}

@app.post("/api/v2/accounts/delete")
async def delete_account_v2(account_id: str = Form(...)):
    """删除账号"""
    try:
        sys.path.insert(0, str(BASE_DIR))
        from account_manager import get_account_manager
        manager = get_account_manager()
        result = manager.delete_account(account_id)
        return result
    except Exception as e:
        return {"success": False, "error": str(e)}

@app.get("/api/v2/accounts/status")
async def check_account_status(account_id: str):
    """检测账号登录状态"""
    try:
        sys.path.insert(0, str(BASE_DIR))
        from account_manager import get_account_manager
        manager = get_account_manager()
        result = manager.check_login_status(account_id)
        return {"success": True, "result": result}
    except Exception as e:
        return {"success": False, "error": str(e)}

@app.get("/api/v2/accounts/scan-chromium")
async def scan_chromium_profiles():
    """扫描Chromium中的所有Profile"""
    try:
        sys.path.insert(0, str(BASE_DIR))
        from account_manager import scan_chromium_profiles
        profiles = scan_chromium_profiles()
        updated = _sync_shortcuts_config(profiles)
        if updated:
            print(f"[INFO] 自动更新快捷方式配置: {updated}")
        return {"success": True, "profiles": profiles}
    except Exception as e:
        import traceback
        traceback.print_exc()
        return {"success": False, "error": str(e)}

def _sync_shortcuts_config(profiles: list) -> list:
    """同步快捷方式配置文件"""
    import re
    shortcuts_config_path = SHORTCUTS_DIR / "accounts.json"
    shortcuts_config_path.parent.mkdir(parents=True, exist_ok=True)
    
    existing_accounts = {}
    if shortcuts_config_path.exists():
        try:
            with open(shortcuts_config_path, 'r', encoding='utf-8') as f:
                config = json.load(f)
                existing_accounts = config.get('accounts', {})
        except:
            pass
    
    chrome_exe = r"C:\Users\Administrator\AppData\Local\Chromium\Application\chrome.exe"
    user_data_dir = r"C:\Users\Administrator\AppData\Local\Chromium\User Data"
    updated = []
    
    for profile in profiles:
        if not profile.get('has_douyin'):
            continue 
        
        profile_path = profile.get('path', '')
        display_name = profile.get('display_name', '')
        
        digit_match = re.search(r'\d{4}', display_name)
        if digit_match:
            account_name = digit_match.group(0)
        else:
            if 'Default' in profile_path:
                account_name = 'Default'
            else:
                pm = re.search(r'Profile\s*(\d+)', profile_path)
                account_name = pm.group(1) if pm else None
        
        if not account_name:
            continue
        
        if account_name not in existing_accounts:
            if 'Default' in profile_path:
                profile_directory = 'Default'
            else:
                pm = re.search(r'[Pp]rofile\s*(\d+)', profile_path)
                profile_directory = f"Profile {pm.group(1)}" if pm else profile_path.split('Profile')[-1].strip()
            
            existing_accounts[account_name] = {
                "name": account_name,
                "chrome_exe": chrome_exe,
                "user_data_dir": user_data_dir,
                "profile_directory": profile_directory
            }
            updated.append(account_name)
            print(f"[INFO] 添加账号到快捷方式配置: {account_name}")
    
    with open(shortcuts_config_path, 'w', encoding='utf-8') as f:
        json.dump({"accounts": existing_accounts}, f, ensure_ascii=False, indent=2)
    
    return updated

@app.post("/api/v2/accounts/import-chromium")
async def import_chromium_profile(profile_path: str = Form(...), name: str = Form(...)):
    """导入Chromium Profile到系统"""
    try:
        sys.path.insert(0, str(BASE_DIR))
        from account_manager import get_account_manager
        manager = get_account_manager()
        result = manager.import_chromium_profile(profile_path, name)
        return result
    except Exception as e:
        return {"success": False, "error": str(e)}

@app.post("/api/v2/accounts/refresh")
async def refresh_accounts_status():
    """刷新所有账号状态"""
    try:
        sys.path.insert(0, str(BASE_DIR))
        from account_manager import get_account_manager
        manager = get_account_manager()
        accounts = manager.refresh_login_status()
        return {"success": True, "accounts": accounts}
    except Exception as e:
        return {"success": False, "error": str(e)}

@app.post("/api/v2/publish/batch")
async def batch_publish_v2(
    video_path: str = Form(...),
    account_ids: str = Form(""),
    title_template: str = Form("视频 {index}"),
    tags: str = Form("#美妆,#护肤"),
):
    """批量发布视频到指定账号 (对接 TaskScheduler 调度器)"""
    try:
        sys.path.insert(0, str(BASE_DIR))
        from task_scheduler import TaskScheduler
        from account_manager import get_account_manager

        account_id_list = [aid.strip() for aid in account_ids.split(",") if aid.strip()]
        manager = get_account_manager()
        accounts = []
        for aid in account_id_list:
            acc = manager.get_account(aid)
            if acc:
                accounts.append(acc)

        if not accounts:
            return {"success": False, "error": "没有可用账号"}

        tag_list = [t.strip() for t in tags.split(",") if t.strip()]

        videos = []
        if os.path.isdir(video_path):
            for ext in ["*.mp4", "*.mov", "*.avi"]:
                videos.extend(Path(video_path).glob(ext))
            videos = [str(v) for v in videos]
        else:
            videos = [video_path]

        scheduler = TaskScheduler(max_workers=min(5, len(accounts)))
        distribution = scheduler.distribute_evenly(accounts, videos)

        results = scheduler.run_batch(
            distribution=distribution,
            title_template=title_template,
            tags=tag_list,
            delay_range=(5, 15)
        )

        scheduler.stop()

        return {"success": True, "results": results}

    except Exception as e:
        import traceback
        traceback.print_exc()
        return {"success": False, "error": str(e)}

# ============== 启动 ==============

@app.on_event("startup")
async def startup():
    init_db()
    init_douyin_db()
    start_worker_background()
    print("Backend started: http://localhost:8000")

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
