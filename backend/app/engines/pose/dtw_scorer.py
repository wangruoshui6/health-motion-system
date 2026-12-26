import json
import math
from typing import Dict, List
import numpy as np

from app.core.config import DATA_DIR

_TEMPLATE_CACHE: Dict | None = None


def load_standard_templates() -> Dict:
    global _TEMPLATE_CACHE
    if _TEMPLATE_CACHE is None:
        with open(DATA_DIR / "standard_templates.json", "r", encoding="utf-8") as f:
            _TEMPLATE_CACHE = json.load(f)
    return _TEMPLATE_CACHE


def resample_sequence(seq: List[float], target_len: int = 20) -> List[float]:
    """线性重采样角度时序曲线到固定长度，兼顾不同帧率与动作节奏。"""
    if not seq:
        return [0.0] * target_len
    if len(seq) == 1:
        return [float(seq[0])] * target_len
    x_old = np.linspace(0.0, 1.0, len(seq))
    x_new = np.linspace(0.0, 1.0, target_len)
    return [float(v) for v in np.interp(x_new, x_old, seq)]


def compute_dtw_distance(seq_a: List[float], seq_b: List[float]) -> float:
    """
    手写经典动态规划 DTW（Dynamic Time Warping），返回平均路径对齐误差（单位：度）。
    能够消除用户动作快慢与标准模板不一致带来的相位偏差。
    """
    n, m = len(seq_a), len(seq_b)
    if n == 0 or m == 0:
        return 90.0

    dp = [[math.inf] * (m + 1) for _ in range(n + 1)]
    dp[0][0] = 0.0
    for i in range(1, n + 1):
        ai = seq_a[i - 1]
        for j in range(1, m + 1):
            cost = abs(ai - seq_b[j - 1])
            dp[i][j] = cost + min(dp[i - 1][j], dp[i][j - 1], dp[i - 1][j - 1])

    # 按路径期望长度 (n + m) / 2 归一化为平均单步角度偏差
    return dp[n][m] / ((n + m) / 2.0)


def score_rep_by_dtw(
    rep_angles: List[float], exercise_type: str, penalty_points: float = 0.0
) -> float:
    """
    计算单次动作的 DTW 标准度评分（0~100）。
    结合曲线对齐误差与严重错误姿态扣分，得到客观量化得分。
    """
    templates = load_standard_templates()
    tpl = templates.get(exercise_type, templates["squat"])
    template_curve: List[float] = tpl["template_curve"]

    resampled = resample_sequence(rep_angles, len(template_curve))
    avg_angle_err = compute_dtw_distance(resampled, template_curve)

    # 高斯衰减映射到 0~100：平均偏差 0° -> 100分，10° -> ~91分，25° -> ~68分，40° -> ~44分
    base_score = 100.0 * math.exp(-((avg_angle_err / 42.0) ** 1.65))
    final_score = max(25.0, min(100.0, base_score - penalty_points))
    return round(final_score, 1)
