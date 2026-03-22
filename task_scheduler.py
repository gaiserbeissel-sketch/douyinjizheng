"""
抖音矩阵 - 任务调度器 v3 (RPA 纯净排队版)
功能: 接收前端与 main.py 的派发指令，平均分配视频，并强制串行执行 RPA 动作
核心防线: 强制锁定单线程 (max_workers=1)，绝对禁止鼠标和键盘的物理并发冲突！
"""

import os
import sys
import time
import random
from pathlib import Path
from typing import Dict, List, Optional
from concurrent.futures import ThreadPoolExecutor, as_completed

# 导入我们刚刚锻造的最新 RPA 发布器
from rpa_publisher import RPAPublisher

class TaskScheduler:
    def __init__(self, max_workers: int = 1):
        """
        初始化调度器
        注意：为了 RPA 物理鼠标的绝对安全，无论外部传入多少 max_workers，
        内部执行时都会被强制降维到 1 (串行执行)。
        """
        # 强制锁死为 1
        self.max_workers = 1 
        self._stopped = False
        print(f"[军令] RPA 任务调度器已启动 (防并发结界已开启，强制单线排队模式)")

    def distribute_evenly(self, accounts: List[Dict], videos: List[str]) -> List[Dict]:
        """
        战术分配：将多个视频均匀分配给多个账号 (轮询发牌算法)
        
        Args:
            accounts: 账号字典列表，例如 [{'name': '1854'}, {'name': '5791'}]
            videos: 视频绝对路径列表
            
        Returns:
            分配好的任务列表
        """
        distribution = []
        if not accounts or not videos:
            print("[警报] 账号或视频列表为空，无法分配！")
            return distribution
            
        print(f"[战术分配] 收到 {len(videos)} 个视频，准备分配给 {len(accounts)} 个账号...")
        
        for i, video in enumerate(videos):
            # 轮询获取账号 (例如: 1发给A, 2发给B, 3发给C, 4发给A...)
            account = accounts[i % len(accounts)]
            
            task = {
                "account_name": account.get("name", ""),
                "video_path": video,
                "video_index": i + 1  # 用于替换 {index} 占位符
            }
            distribution.append(task)
            print(f"  -> 视频 {os.path.basename(video)} 分配给账号: {task['account_name']}")
            
        return distribution

    def _run_single_task(self, account_name: str, video_path: str, title: str, tags: List[str]) -> Dict:
        """
        单兵执行逻辑：呼叫 RPA 执行器
        """
        if self._stopped:
            return {"success": False, "account_name": account_name, "message": "统帅已下达强制终止指令"}
            
        print(f"\n{'='*60}")
        print(f"[调度器] ---> 呼叫 RPA 执行器: 账号 [{account_name}]")
        print(f"{'='*60}")
        
        # 实例化 RPA 发布器
        publisher = RPAPublisher(account_name=account_name)
        
        # 传入动态参数执行发布
        result = publisher.publish(
            video_path=video_path,
            title=title,
            tags=tags
        )
        
        # 将账号名补齐进战报中，方便前端界面展示
        result["account_name"] = account_name
        return result

    def run_batch(self, distribution: List[Dict], title_template: str, tags: List[str], delay_range: tuple) -> List[Dict]:
        """
        军团出击：执行所有分配好的任务
        """
        results = []
        total_tasks = len(distribution)
        
        print(f"\n[全军出击] 共计 {total_tasks} 个战术目标，开始执行...")
        
        # 核心结界：使用单线程池，确保上一个窗口没关闭前，下一个绝对不会打开
        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            future_to_task = {}
            
            # 将所有任务装填进执行池
            for task in distribution:
                # 动态生成专属标题 (将模板中的 {index} 替换为真实的序号)
                current_title = title_template.replace("{index}", str(task["video_index"]))
                
                future = executor.submit(
                    self._run_single_task,
                    task["account_name"],
                    task["video_path"],
                    current_title,
                    tags
                )
                future_to_task[future] = task
                
            # 监听战报回收
            completed_count = 0
            for future in as_completed(future_to_task):
                task = future_to_task[future]
                completed_count += 1
                try:
                    res = future.result()
                    results.append(res)
                except Exception as e:
                    print(f"[溃败] 任务崩溃 - 账号: {task['account_name']}, 错误: {str(e)}")
                    results.append({"success": False, "account_name": task["account_name"], "message": f"系统崩溃: {str(e)}"})
                
                # [防风控与资源释放缓冲] 
                # 如果不是最后一个任务，并且统帅没有喊停，就在两个账号之间进行随机时长的静默休眠
                if completed_count < total_tasks and not self._stopped:
                    delay = random.uniform(delay_range[0], delay_range[1])
                    print(f"\n[战术静默] 账号切换中，为防止抖音风控监测，系统将随机休眠 {delay:.1f} 秒...")
                    time.sleep(delay)
                    
        print(f"\n[战役通报] 所有批次任务执行完毕，共执行 {len(results)} 单。")
        return results

    def stop(self):
        """紧急叫停指令"""
        self._stopped = True
        print("[调度器] 收到紧急终止信号，后续任务将被取消！")
