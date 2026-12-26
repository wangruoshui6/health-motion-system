import math
from typing import Tuple

Point2D = Tuple[float, float]


def calc_angle(a: Point2D, b: Point2D, c: Point2D) -> float:
    """
    计算三点夹角 ∠ABC（单位：度，范围 0°~180°）
    a, b, c 为归一化或像素坐标 (x, y)
    """
    bax, bay = a[0] - b[0], a[1] - b[1]
    bcx, bcy = c[0] - b[0], c[1] - b[1]
    norm_ba = math.hypot(bax, bay)
    norm_bc = math.hypot(bcx, bcy)
    if norm_ba < 1e-6 or norm_bc < 1e-6:
        return 180.0
    cos_val = (bax * bcx + bay * bcy) / (norm_ba * norm_bc)
    cos_val = max(-1.0, min(1.0, cos_val))
    return math.degrees(math.acos(cos_val))


def calc_vertical_inclination(top: Point2D, bottom: Point2D) -> float:
    """
    计算躯干线段 (bottom -> top) 与竖直向上方向之间的夹角（度）。
    完全直立为 0°，弯腰越严重角度越大。
    """
    vx = top[0] - bottom[0]
    vy = top[1] - bottom[1]  # 图像坐标 y 向下，竖直向上向量为 (0, -1)
    norm = math.hypot(vx, vy)
    if norm < 1e-6:
        return 0.0
    cos_val = (-vy) / norm
    cos_val = max(-1.0, min(1.0, cos_val))
    return math.degrees(math.acos(cos_val))


def euclidean_dist(p1: Point2D, p2: Point2D) -> float:
    return math.hypot(p1[0] - p2[0], p1[1] - p2[1])
