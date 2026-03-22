"""
Worker - 任务处理器
从SQLite队列获取任务并执行视频生成
"""

import os
import sys
import json
import sqlite3
import time
import asyncio
from pathlib import Path
from datetime import datetime
import edge_tts
from moviepy import AudioFileClip

BASE_DIR = Path(__file__).parent.parent
DB_PATH = BASE_DIR / "worker" / "queue.db"
LOG_DIR = BASE_DIR / "logs"
OUTPUT_DIR = BASE_DIR / "output"

if sys.platform == "win32":
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8")
else:
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8")

LOG_DIR.mkdir(exist_ok=True)
OUTPUT_DIR.mkdir(exist_ok=True)

MAX_CONCURRENT_TASKS = 4


def log(msg):
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


def get_pending_task():
    """获取一个待处理任务"""
    conn = sqlite3.connect(str(DB_PATH))
    cursor = conn.execute("""
        SELECT id, task_id, task_config 
        FROM task_queue 
        WHERE status = 'pending' 
        ORDER BY created_at ASC 
        LIMIT 1
    """)
    row = cursor.fetchone()
    conn.close()

    if row:
        task_id = row[1]
        config = json.loads(row[2])
        conn = sqlite3.connect(str(DB_PATH))
        conn.execute(
            "UPDATE task_queue SET status = 'processing' WHERE task_id = ?", (task_id,)
        )
        conn.commit()
        conn.close()
        return config
    return None


def update_task_status(task_id, status, error=None, progress=None):
    """更新任务状态"""
    conn = sqlite3.connect(str(DB_PATH))

    if progress is not None:
        cursor = conn.execute(
            "SELECT task_config FROM task_queue WHERE task_id = ?", (task_id,)
        )
        row = cursor.fetchone()
        if row:
            config = json.loads(row[0])
            config["progress"] = progress
            config_json = json.dumps(config, ensure_ascii=False)
            if error:
                conn.execute(
                    "UPDATE task_queue SET status = ?, task_config = ? WHERE task_id = ?",
                    (status, config_json, task_id),
                )
            else:
                conn.execute(
                    "UPDATE task_queue SET status = ?, task_config = ? WHERE task_id = ?",
                    (status, config_json, task_id),
                )
    else:
        if error:
            conn.execute(
                "UPDATE task_queue SET status = ?, task_config = ? WHERE task_id = ?",
                (status, json.dumps({"error": error}), task_id),
            )
        else:
            conn.execute(
                "UPDATE task_queue SET status = ? WHERE task_id = ?", (status, task_id)
            )
    conn.commit()
    conn.close()


async def generate_tts_audio(text, voice, output_path, retry=3):
    """生成TTS音频"""
    for attempt in range(retry):
        try:
            communicate = edge_tts.Communicate(text, voice)
            await communicate.save(output_path)
            return True
        except Exception as e:
            log(f"TTS生成失败 (尝试 {attempt + 1}/{retry}): {e}")
            if attempt < retry - 1:
                await asyncio.sleep(2)
    return False


def get_audio_duration(audio_path):
    """获取音频时长"""
    try:
        audio = AudioFileClip(audio_path)
        duration = audio.duration
        audio.close()
        return duration
    except Exception as e:
        log(f"获取音频时长失败: {e}")
        return 5.0


def import_video_generator():
    """动态导入视频生成模块"""
    video_module_dir = BASE_DIR / "护肤品" / "video_generator.py"
    if not video_module_dir.exists():
        log(f"错误: 视频生成模块不存在: {video_module_dir}")
        return None

    import importlib.util

    spec = importlib.util.spec_from_file_location("video_generator", video_module_dir)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def estimate_duration_from_text(text, chars_per_second=4.0):
    """根据文字字数估算朗读时长（秒）
    默认阅读速度: 4字/秒
    """
    if not text:
        return 5.0  # 默认5秒
    char_count = len(text.strip())
    duration = max(3.0, char_count / chars_per_second)  # 最少3秒
    return min(duration, 60.0)  # 最多60秒


async def process_task(config):
    """处理单个任务"""
    task_id = config["task_id"]
    log(f"开始处理任务: {task_id}")

    try:
        output_dir = config["output_dir"]
        os.makedirs(output_dir, exist_ok=True)

        video_module = import_video_generator()
        if not video_module:
            raise Exception("无法加载视频生成模块")

        input_videos = config.get("input_videos", [])
        subtitles = config.get("subtitles", [])
        output_count = config.get("output_count", 1)
        use_tts = config.get("use_tts", False)
        tts_voice = config.get("tts_voice", "zh-CN-XiaoxiaoNeural")
        banner_text = config.get("banner", "")
        log(f"任务横幅: '{banner_text}'")

        for i in range(output_count):
            log(f"生成视频 {i + 1}/{output_count}")
            update_task_status(
                task_id, "processing", progress=f"生成视频 {i + 1}/{output_count}"
            )

            video_path = input_videos[i % len(input_videos)] if input_videos else None
            subtitle_text = subtitles[i] if i < len(subtitles) else ""

            # 根据字幕字数计算预估时长
            estimated_duration = estimate_duration_from_text(subtitle_text)
            log(f"字幕字数: {len(subtitle_text)} 字, 预估时长: {estimated_duration}秒")

            audio_path = os.path.join(output_dir, f"audio_{i + 1}.mp3")

            if use_tts and subtitle_text:
                success = await generate_tts_audio(subtitle_text, tts_voice, audio_path)
                if not success:
                    log(f"视频 {i + 1} TTS生成失败，跳过")
                    continue
                # TTS生成成功后，使用实际音频时长
                actual_duration = get_audio_duration(audio_path)
                video_duration = actual_duration + 2  # 预留2秒
                log(f"TTS实际时长: {actual_duration}秒, 视频时长: {video_duration}秒")
            else:
                # 没有TTS时，使用字幕字数预估的时长
                video_duration = estimated_duration
                log(f"无TTS，使用预估时长: {video_duration}秒")
                audio_path = None

            if video_module and video_path and os.path.exists(video_path):
                try:
                    log(f"视频 {i + 1} - 横幅: '{banner_text}'")
                    video_module.generate_video(
                        video_path=video_path,
                        audio_path=audio_path,
                        subtitle_text=subtitle_text,
                        output_path=os.path.join(
                            output_dir, f"final_video_{i + 1}.mp4"
                        ),
                        watermark_text=banner_text,
                        target_duration=video_duration,  # 传入计算的时长
                    )
                    log(f"视频 {i + 1} 生成完成")
                except Exception as e:
                    log(f"视频 {i + 1} 生成失败: {e}")

        update_task_status(task_id, "completed", progress="已完成")
        log(f"任务 {task_id} 完成")

    except Exception as e:
        log(f"任务 {task_id} 失败: {e}")
        update_task_status(task_id, "failed", str(e))


async def main():
    """主循环"""
    log("=" * 50)
    log("Worker 启动成功")
    log(f"数据库: {DB_PATH}")
    log("=" * 50)

    while True:
        try:
            task = get_pending_task()
            if task:
                await process_task(task)
            else:
                time.sleep(2)
        except Exception as e:
            log(f"Worker错误: {e}")
            time.sleep(5)


if __name__ == "__main__":
    asyncio.run(main())
