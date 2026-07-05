# ============================================================
#  stats.py - 系统性能统计模块
#  记录：状态识别分布、评分统计、帧率、数据导出
#  对应开题报告预期成果：状态分类准确率评估（目标>85%）
# ============================================================

import csv
import os
import numpy as np
from datetime import datetime
from collections import defaultdict


class StatsCollector:
    """
    系统性能统计收集器
    - 记录每帧的状态识别结果和评分
    - 统计各状态出现频次和占比
    - 计算平均评分和帧率
    - 支持导出CSV数据文件
    """

    STATE_ORDER = ["准备姿态", "引拍起始", "抛球蓄力", "蹬地发力", "击球瞬间", "随挥跟进", "疲劳预警", "检测中..."]

    def __init__(self):
        self.reset()

    def reset(self):
        self.records        = []          # 每帧记录
        self.state_counts   = defaultdict(int)
        self.score_buf      = []
        self.fps_buf        = []
        self.start_time     = datetime.now()
        self.total_frames   = 0
        self.detected_frames = 0          # 成功检测到人的帧数

    def record(self, state: str, score: int, angles: dict, fps: float = 0):
        self.total_frames += 1
        self.state_counts[state] += 1
        if state != "检测中...":
            self.detected_frames += 1
            self.score_buf.append(score)
        if fps > 0:
            self.fps_buf.append(fps)
        self.records.append({
            'frame':   self.total_frames,
            'state':   state,
            'score':   score,
            'r_elbow': round(angles.get('r_elbow', 0), 1),
            'r_knee':  round(angles.get('r_knee',  0), 1),
            'r_shoulder': round(angles.get('r_shoulder', 0), 1),
            'trunk':   round(angles.get('trunk',   0), 1),
        })

    def get_summary(self) -> dict:
        """返回统计摘要"""
        total = max(self.total_frames, 1)
        detected = max(self.detected_frames, 1)

        # 各状态占比（排除"检测中"）
        state_pct = {}
        for state in self.STATE_ORDER:
            cnt = self.state_counts.get(state, 0)
            state_pct[state] = round(cnt / total * 100, 1)

        # 有效检测率（检测到人的帧占总帧数比例）
        detection_rate = round(self.detected_frames / total * 100, 1)

        # 平均评分
        avg_score = round(np.mean(self.score_buf), 1) if self.score_buf else 0
        max_score = max(self.score_buf) if self.score_buf else 0

        # 平均帧率
        avg_fps = round(np.mean(self.fps_buf), 1) if self.fps_buf else 0

        # 主要状态（出现最多的非"检测中"状态）
        valid_counts = {k: v for k, v in self.state_counts.items()
                        if k not in ("检测中...",)}
        dominant = max(valid_counts, key=valid_counts.get) if valid_counts else "---"

        return {
            'total_frames':    self.total_frames,
            'detected_frames': self.detected_frames,
            'detection_rate':  detection_rate,
            'avg_score':       avg_score,
            'max_score':       max_score,
            'avg_fps':         avg_fps,
            'state_pct':       state_pct,
            'dominant_state':  dominant,
            'duration_sec':    round((datetime.now() - self.start_time).total_seconds(), 1),
        }

    def export_csv(self, save_dir: str) -> str:
        """导出逐帧数据到CSV，用于论文实验数据分析"""
        os.makedirs(save_dir, exist_ok=True)
        ts   = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = os.path.join(save_dir, f"tennis_stats_{ts}.csv")

        with open(path, 'w', newline='', encoding='utf-8-sig') as f:
            writer = csv.DictWriter(f, fieldnames=[
                'frame', 'state', 'score', 'r_elbow', 'r_knee', 'r_shoulder', 'trunk'])
            writer.writeheader()
            writer.writerows(self.records)

        # 同时导出摘要
        summary = self.get_summary()
        summary_path = os.path.join(save_dir, f"tennis_summary_{ts}.txt")
        with open(summary_path, 'w', encoding='utf-8') as f:
            f.write("=" * 40 + "\n")
            f.write("  系统性能统计报告\n")
            f.write("=" * 40 + "\n")
            f.write(f"分析总帧数：{summary['total_frames']} 帧\n")
            f.write(f"有效检测帧：{summary['detected_frames']} 帧\n")
            f.write(f"人体检测率：{summary['detection_rate']}%\n")
            f.write(f"平均动作评分：{summary['avg_score']} 分\n")
            f.write(f"最高动作评分：{summary['max_score']} 分\n")
            f.write(f"平均处理帧率：{summary['avg_fps']} FPS\n")
            f.write(f"主要运动状态：{summary['dominant_state']}\n")
            f.write(f"分析时长：{summary['duration_sec']} 秒\n")
            f.write("\n各状态识别占比：\n")
            for state, pct in summary['state_pct'].items():
                if pct > 0:
                    f.write(f"  {state}：{pct}%\n")

        return path
