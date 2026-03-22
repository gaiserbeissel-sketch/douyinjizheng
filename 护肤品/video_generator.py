"""
视频生成模块
使用MoviePy处理视频，智能添加防越界字幕和水印
"""

import os
import sys
import re
import tempfile
import uuid
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

try:
    from moviepy import (
        VideoFileClip,
        AudioFileClip,
        CompositeVideoClip,
        TextClip,
        ColorClip,
        ImageClip,
        concatenate_videoclips,
    )
except ImportError:
    from moviepy.editor import (
        VideoFileClip,
        AudioFileClip,
        CompositeVideoClip,
        TextClip,
        ColorClip,
        ImageClip,
        concatenate_videoclips,
    )


def generate_video(
    video_path, audio_path, subtitle_text, output_path, watermark_text="", target_duration=None
):
    """生成最终视频"""
    print(f"开始生成视频: {output_path}")
    print(f"收到水印参数: watermark_text='{watermark_text}'")

    # 计算目标时长
    if target_duration is None:
        if audio_path and os.path.exists(audio_path):
            audio_clip = AudioFileClip(audio_path)
            target_duration = audio_clip.duration + 2
            print(f"音频时长: {audio_clip.duration}s, 目标时长: {target_duration}s")
        else:
            video = VideoFileClip(video_path)
            target_duration = min(video.duration, 10)
            print(f"无音频，使用视频时长: {target_duration}s")
    else:
        print(f"指定目标时长: {target_duration}s")

    audio_clip = None
    if audio_path and os.path.exists(audio_path):
        audio_clip = AudioFileClip(audio_path)

    video = VideoFileClip(video_path)

    # 循环或裁剪视频画面以匹配目标时长
    if video.duration > target_duration:
        video = video.subclipped(0, target_duration)
    else:
        repeat_count = int(target_duration / video.duration) + 1
        clips = [video] * repeat_count
        video = concatenate_videoclips(clips).subclipped(0, target_duration)

    if audio_clip:
        video = video.with_audio(audio_clip)

    subtitle_clip = None
    if subtitle_text:
        try:
            subtitle_clip = create_subtitle_clip(
                subtitle_text, video.size, video.duration
            )
        except Exception as e:
            print(f"字幕生成失败: {e}")
            import traceback
            traceback.print_exc()

    watermark_clip = None
    if watermark_text:
        try:
            watermark_clip = create_watermark_clip(
                watermark_text, video.size, video.duration
            )
        except Exception as e:
            print(f"水印生成失败: {e}")

    # 组装所有图层
    final_clips = [video]
    if subtitle_clip:
        final_clips.append(subtitle_clip)
    if watermark_clip:
        final_clips.append(watermark_clip)

    final_video = CompositeVideoClip(final_clips)

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    final_video.write_videofile(
        output_path,
        fps=30,
        codec="libx264",
        audio_codec="aac",
        threads=4,
        preset="ultrafast",
    )

    video.close()
    if audio_clip:
        audio_clip.close()
    final_video.close()

    print(f"视频生成完成: {output_path}")


def split_sentences(text):
    """根据标点符号分割长文本为句子列表"""
    sentences = re.split(r"[。！？\n]+", text)
    sentences = [s.strip() for s in sentences if s.strip()]
    return sentences


def get_compatible_font(font_size):
    """跨平台获取可用中文字体"""
    font_paths = [
        "C:/Windows/Fonts/msyh.ttc",       # Windows 微软雅黑
        "C:/Windows/Fonts/msyhbd.ttc",     # Windows 微软雅黑粗体
        "C:/Windows/Fonts/simhei.ttf",     # Windows 黑体
        "/System/Library/Fonts/PingFang.ttc",      # Mac 苹方
        "/System/Library/Fonts/STHeiti Light.ttc", # Mac 华文黑体
    ]
    for font_path in font_paths:
        try:
            return ImageFont.truetype(font_path, font_size)
        except IOError:
            continue
    return ImageFont.load_default()


def wrap_text_to_lines(text, font, max_width, draw):
    """智能换行：将文本截断为多行，确保不超过最大宽度"""
    lines = []
    current_line = ""
    for char in text:
        test_line = current_line + char
        bbox = draw.textbbox((0, 0), test_line, font=font)
        test_width = bbox[2] - bbox[0]
        if test_width <= max_width:
            current_line = test_line
        else:
            if current_line:
                lines.append(current_line)
            current_line = char
    if current_line:
        lines.append(current_line)
    return lines


def create_subtitle_clip(text, size, duration):
    """创建竖屏自适应、带描边的防越界字幕"""
    width, height = size
    if not text:
        return None

    sentences = split_sentences(text)
    if not sentences:
        return None

    # 计算总字数，用于智能分配每句话的展示时间
    total_chars = sum(len(s) for s in sentences)
    audio_duration = duration - 1 if duration > 1 else duration

    # 根据视频宽度动态计算字体大小 (适配各种分辨率)
    font_size = int(width * 0.055) 
    font = get_compatible_font(font_size)
    stroke_width = max(2, int(font_size * 0.08))

    # 手机竖屏安全宽度：左右各留白 10%
    max_text_width = int(width * 0.8)

    subtitle_clips = []
    current_time = 0.0 # 从 0 秒开始，修复了原版 -1.5 的 Bug

    # 临时目录，跨平台兼容
    temp_dir = tempfile.gettempdir()

    for i, sentence in enumerate(sentences):
        try:
            # 根据字数智能计算该句子的停留时长
            sentence_duration = (len(sentence) / total_chars) * audio_duration if total_chars else 3
            
            # 创建一个用于测量的临时绘图对象
            temp_img = Image.new("RGBA", (1, 1), (0, 0, 0, 0))
            temp_draw = ImageDraw.Draw(temp_img)
            
            # 智能换行
            lines = wrap_text_to_lines(sentence, font, max_text_width, temp_draw)
            
            # 计算多行文本的总高度和最大宽度
            line_heights = []
            max_line_width = 0
            for line in lines:
                bbox = temp_draw.textbbox((0, 0), line, font=font)
                lw = bbox[2] - bbox[0]
                lh = bbox[3] - bbox[1]
                max_line_width = max(max_line_width, lw)
                line_heights.append(lh)
            
            line_spacing = int(font_size * 0.3)
            total_text_height = sum(line_heights) + line_spacing * (len(lines) - 1)

            # 创建带透明背景的画布
            # 【修复】：增加画布高度填充，预留额外的垂直空间，防止字体 descent 被裁断
            # 基础填充用于描边
            base_padding = stroke_width * 2
            # 额外填充用于字体 descent 测量误差缓冲
            extra_padding = int(font_size * 0.2)
            total_vertical_padding = base_padding + extra_padding
            
            canvas_width = width
            canvas_height = total_text_height + total_vertical_padding * 2
            img = Image.new("RGBA", (canvas_width, canvas_height), (0, 0, 0, 0))
            draw = ImageDraw.Draw(img)

            # 逐行绘制带有黑色描边的文字
            current_y = total_vertical_padding
            for j, line in enumerate(lines):
                bbox = draw.textbbox((0, 0), line, font=font)
                lw = bbox[2] - bbox[0]
                x = (canvas_width - lw) // 2 # 居中对齐
                
                # 绘制八个方向的粗描边 (Stroke)
                for dx in range(-stroke_width, stroke_width + 1):
                    for dy in range(-stroke_width, stroke_width + 1):
                        if dx == 0 and dy == 0:
                            continue
                        draw.text((x + dx, current_y + dy), line, fill=(0, 0, 0, 255), font=font)
                
                # 绘制主体白色文字
                draw.text((x, current_y), line, fill=(255, 255, 255, 255), font=font)
                
                current_y += line_heights[j] + line_spacing

            # 保存为临时图片供 MoviePy 读取
            temp_path = os.path.join(temp_dir, f"subtitle_{uuid.uuid4().hex}.png")
            img.save(temp_path)

            # 载入字幕图片并设置出现时间和位置
            # 【优化】：将安全区位置下移，从顶部往下 88% 的位置开始向上摆放字幕
            placement_line_y = int(height * 0.88)
            safe_y = placement_line_y - canvas_height
            
            sub_clip = ImageClip(temp_path).with_duration(sentence_duration)
            sub_clip = sub_clip.with_position(("center", safe_y))
            sub_clip = sub_clip.with_start(current_time)

            subtitle_clips.append(sub_clip)
            print(f"  [字幕] 句子 {i + 1}: '{sentence}' 起始:{current_time:.2f}s 时长:{sentence_duration:.2f}s")

            current_time += sentence_duration

        except Exception as e:
            print(f"字幕句子创建失败: {e}")
            continue

    if not subtitle_clips:
        return None

    result = CompositeVideoClip(subtitle_clips, size=(width, height))
    result = result.with_duration(audio_duration)
    return result


def create_watermark_clip(text, size, duration):
    """创建门头水印（顶部防遮挡横幅）"""
    width, height = size
    if not text:
        return None

    font_size = int(width * 0.045)
    font = get_compatible_font(font_size)
    
    banner_height = int(font_size * 2)
    img = Image.new("RGBA", (width, banner_height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    bbox = draw.textbbox((0, 0), text, font=font)
    text_width = bbox[2] - bbox[0]
    text_height = bbox[3] - bbox[1]

    x = (width - text_width) // 2
    y = (banner_height - text_height) // 2

    # 绘制带阴影的横幅
    draw.text((x + 2, y + 2), text, fill=(0, 0, 0, 150), font=font)
    draw.text((x, y), text, fill=(255, 215, 0, 255), font=font) # 金黄色水印

    temp_path = os.path.join(tempfile.gettempdir(), f"watermark_{uuid.uuid4().hex}.png")
    img.save(temp_path)

    watermark = ImageClip(temp_path).with_duration(duration)
    # 定位在顶部往下 8% 的位置 (避开刘海屏和抖音顶部标签)
    watermark = watermark.with_position(("center", int(height * 0.08)))

    return watermark


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        generate_video(
            video_path=sys.argv[1],
            audio_path=sys.argv[2] if len(sys.argv) > 2 else None,
            subtitle_text=sys.argv[3] if len(sys.argv) > 3 else "",
            output_path=sys.argv[4] if len(sys.argv) > 4 else "output.mp4",
            watermark_text=sys.argv[5] if len(sys.argv) > 5 else "",
        )
