import math
from typing import Dict, List, Tuple
import cv2
import numpy as np

from app.engines.pose.analyzers.base import LandmarkMap


def _lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def _smoothstep(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def _draw_studio_backdrop(w: int = 640, h: int = 480) -> np.ndarray:
    """绘制深色科技风运动分析实验室网格背景。"""
    img = np.zeros((h, w, 3), dtype=np.uint8)
    for y in range(h):
        ratio = y / h
        img[y, :] = (
            int(_lerp(28, 14, ratio)),
            int(_lerp(20, 12, ratio)),
            int(_lerp(16, 10, ratio)),
        )
    for x in range(0, w, 40):
        cv2.line(img, (x, 0), (x, h), (38, 32, 26), 1)
    for y in range(0, h, 40):
        cv2.line(img, (0, y), (w, y), (38, 32, 26), 1)
    floor_y = int(h * 0.86)
    cv2.line(img, (30, floor_y), (w - 30, floor_y), (90, 115, 130), 2)
    return img


def _render_mannequin(canvas: np.ndarray, lm: LandmarkMap, front_view: bool = False) -> np.ndarray:
    """根据骨骼点绘制拟人运动轮廓（支持侧视与正视）。"""
    h, w = canvas.shape[:2]

    def pt(name: str) -> Tuple[int, int]:
        x, y, _ = lm[name]
        return int(x * w), int(y * h)

    body_color = (118, 92, 68)
    if front_view:
        # 正面视角：绘制双臂、双腿与躯干矩形轮廓
        pts_torso = np.array(
            [pt("left_shoulder"), pt("right_shoulder"), pt("right_hip"), pt("left_hip")],
            dtype=np.int32,
        )
        cv2.fillConvexPoly(canvas, pts_torso, (98, 76, 56), cv2.LINE_AA)
        for a, b, thick in [
            ("left_shoulder", "left_elbow", 14),
            ("left_elbow", "left_wrist", 12),
            ("right_shoulder", "right_elbow", 14),
            ("right_elbow", "right_wrist", 12),
            ("left_hip", "left_knee", 18),
            ("left_knee", "left_ankle", 14),
            ("right_hip", "right_knee", 18),
            ("right_knee", "right_ankle", 14),
        ]:
            cv2.line(canvas, pt(a), pt(b), body_color, thick, cv2.LINE_AA)
    else:
        for a, b, thick in [
            ("left_shoulder", "left_hip", 24),
            ("left_hip", "left_knee", 18),
            ("left_knee", "left_ankle", 14),
            ("left_shoulder", "left_elbow", 13),
            ("left_elbow", "left_wrist", 11),
        ]:
            cv2.line(canvas, pt(a), pt(b), body_color, thick, cv2.LINE_AA)

    cv2.circle(canvas, pt("nose"), 19, (132, 106, 80), -1, cv2.LINE_AA)
    return canvas


def _build_squat_landmarks(phase_t: float, mode: str) -> LandmarkMap:
    depth = math.sin(phase_t * math.pi) ** 1.15
    if mode == "shallow":
        depth_factor, lean_deg = 0.48, 24.0 * depth
    elif mode == "lean":
        depth_factor, lean_deg = 0.92, 54.0 * depth
    else:
        depth_factor, lean_deg = 0.96, 26.0 * depth

    d = depth * depth_factor
    ankle = (0.50, 0.84)
    shin_rad = math.radians(4.0 + 24.0 * d)
    knee = (ankle[0] + 0.21 * math.sin(shin_rad), ankle[1] - 0.21 * math.cos(shin_rad))
    thigh_rad = math.radians(6.0 + 78.0 * d)
    hip = (knee[0] - 0.22 * math.sin(thigh_rad), knee[1] - 0.22 * math.cos(thigh_rad))
    torso_rad = math.radians(lean_deg)
    shoulder = (hip[0] + 0.25 * math.sin(torso_rad), hip[1] - 0.25 * math.cos(torso_rad))
    nose = (shoulder[0] + 0.025, shoulder[1] - 0.065)
    arm_reach = 0.14 * d + 0.04
    elbow = (shoulder[0] + arm_reach * 0.7, shoulder[1] + 0.09 * (1 - 0.5 * d))
    wrist = (elbow[0] + arm_reach * 0.85, elbow[1] - 0.01)
    return _mirror_side_landmarks(nose, shoulder, elbow, wrist, hip, knee, ankle)


def _build_pushup_landmarks(phase_t: float, mode: str) -> LandmarkMap:
    depth = math.sin(phase_t * math.pi) ** 1.1
    if mode == "shallow":
        d, sag = depth * 0.45, 0.0
    elif mode == "sag":
        d, sag = depth * 0.90, 0.11 * depth
    else:
        d, sag = depth * 0.95, 0.0

    ankle = (0.20, 0.82)
    wrist = (0.76, 0.83)
    shoulder = (_lerp(0.74, 0.77, d), _lerp(0.49, 0.72, d))
    hip = (_lerp(ankle[0], shoulder[0], 0.52), _lerp(ankle[1], shoulder[1], 0.52) + sag)
    knee = (_lerp(ankle[0], hip[0], 0.50), _lerp(ankle[1], hip[1], 0.50) + sag * 0.35)
    elbow = (_lerp(shoulder[0] - 0.01, shoulder[0] - 0.13, d), _lerp((shoulder[1] + wrist[1]) / 2.0, shoulder[1] - 0.02, d))
    nose = (shoulder[0] + 0.075, shoulder[1] - 0.015)
    return _mirror_side_landmarks(nose, shoulder, elbow, wrist, hip, knee, ankle)


def _build_curl_landmarks(phase_t: float, mode: str) -> LandmarkMap:
    lift = math.sin(phase_t * math.pi) ** 1.1
    if mode == "incomplete":
        curl_angle, swing = _lerp(164.0, 86.0, lift), 0.01
    elif mode == "swing":
        curl_angle, swing = _lerp(164.0, 48.0, lift), 0.085 * lift
    else:
        curl_angle, swing = _lerp(164.0, 44.0, lift), 0.012 * lift

    ankle, knee, hip, shoulder, nose = (0.48, 0.84), (0.49, 0.65), (0.48, 0.47), (0.48, 0.24), (0.50, 0.16)
    elbow = (shoulder[0] + swing, shoulder[1] + 0.15)
    ux, uy = shoulder[0] - elbow[0], shoulder[1] - elbow[1]
    forearm_ang = math.atan2(uy, ux) + math.radians(curl_angle)
    wrist = (elbow[0] + 0.145 * math.cos(forearm_ang), elbow[1] + 0.145 * math.sin(forearm_ang))
    return _mirror_side_landmarks(nose, shoulder, elbow, wrist, hip, knee, ankle)


def _build_jumping_jack_landmarks(phase_t: float, mode: str) -> LandmarkMap:
    """构造正视开合跳生物力学关键点：good / low_arm / narrow_foot"""
    op = math.sin(phase_t * math.pi) ** 1.05
    if mode == "low_arm":
        arm_deg = _lerp(18.0, 102.0, op)
        leg_spread = _lerp(0.04, 0.145, op)
    elif mode == "narrow_foot":
        arm_deg = _lerp(18.0, 152.0, op)
        leg_spread = _lerp(0.04, 0.072, op)
    else:
        arm_deg = _lerp(18.0, 154.0, op)
        leg_spread = _lerp(0.04, 0.155, op)

    cx = 0.50
    jump_y = 0.045 * op
    sy = 0.30 - jump_y
    hy = 0.52 - jump_y
    ay = 0.83 - jump_y * 1.15
    sh_half = 0.075
    hip_half = 0.052

    ls = (cx + sh_half, sy)
    rs = (cx - sh_half, sy)
    lh = (cx + hip_half, hy)
    rh = (cx - hip_half, hy)

    arm_rad = math.radians(arm_deg)
    upper, fore = 0.12, 0.115
    le = (ls[0] + upper * math.sin(arm_rad), ls[1] + upper * math.cos(arm_rad))
    lw = (le[0] + fore * math.sin(arm_rad), le[1] + fore * math.cos(arm_rad))
    re = (rs[0] - upper * math.sin(arm_rad), rs[1] + upper * math.cos(arm_rad))
    rw = (re[0] - fore * math.sin(arm_rad), re[1] + fore * math.cos(arm_rad))

    la = (cx + leg_spread, ay)
    ra = (cx - leg_spread, ay)
    lk = (_lerp(lh[0], la[0], 0.52), _lerp(lh[1], la[1], 0.52))
    rk = (_lerp(rh[0], ra[0], 0.52), _lerp(rh[1], ra[1], 0.52))
    nose = (cx, sy - 0.085)

    return {
        "nose": (nose[0], nose[1], 0.99),
        "left_shoulder": (ls[0], ls[1], 0.99),
        "right_shoulder": (rs[0], rs[1], 0.99),
        "left_elbow": (le[0], le[1], 0.99),
        "right_elbow": (re[0], re[1], 0.99),
        "left_wrist": (lw[0], lw[1], 0.99),
        "right_wrist": (rw[0], rw[1], 0.99),
        "left_hip": (lh[0], lh[1], 0.99),
        "right_hip": (rh[0], rh[1], 0.99),
        "left_knee": (lk[0], lk[1], 0.99),
        "right_knee": (rk[0], rk[1], 0.99),
        "left_ankle": (la[0], la[1], 0.99),
        "right_ankle": (ra[0], ra[1], 0.99),
    }


def _build_plank_landmarks(phase_t: float, mode: str) -> LandmarkMap:
    """构造侧视平板支撑关键点：good / sag (塌腰) / pike (撅臀)"""
    wave = math.sin(phase_t * math.pi)
    if mode == "sag":
        hip_offset = 0.095 * wave  # y增大 -> 髋部下沉塌腰
    elif mode == "pike":
        hip_offset = -0.105 * wave  # y减小 -> 臀部抬高撅臀
    else:
        hip_offset = 0.008 * math.sin(phase_t * math.pi * 2.0)

    ankle = (0.19, 0.81)
    elbow = (0.71, 0.81)
    wrist = (0.81, 0.81)
    shoulder = (0.70, 0.61)
    hip = (_lerp(ankle[0], shoulder[0], 0.50), _lerp(ankle[1], shoulder[1], 0.50) + hip_offset)
    knee = (_lerp(ankle[0], hip[0], 0.50), _lerp(ankle[1], hip[1], 0.50) + hip_offset * 0.35)
    nose = (0.79, 0.58)
    return _mirror_side_landmarks(nose, shoulder, elbow, wrist, hip, knee, ankle)


def _mirror_side_landmarks(nose, shoulder, elbow, wrist, hip, knee, ankle) -> LandmarkMap:
    return {
        "nose": (nose[0], nose[1], 0.98),
        "left_shoulder": (shoulder[0], shoulder[1], 0.99),
        "right_shoulder": (shoulder[0] - 0.015, shoulder[1] + 0.005, 0.85),
        "left_elbow": (elbow[0], elbow[1], 0.99),
        "right_elbow": (elbow[0] - 0.015, elbow[1] + 0.005, 0.85),
        "left_wrist": (wrist[0], wrist[1], 0.99),
        "right_wrist": (wrist[0] - 0.015, wrist[1] + 0.005, 0.85),
        "left_hip": (hip[0], hip[1], 0.99),
        "right_hip": (hip[0] - 0.015, hip[1] + 0.005, 0.85),
        "left_knee": (knee[0], knee[1], 0.99),
        "right_knee": (knee[0] - 0.015, knee[1] + 0.005, 0.85),
        "left_ankle": (ankle[0], ankle[1], 0.99),
        "right_ankle": (ankle[0] - 0.015, ankle[1] + 0.005, 0.85),
    }


def _build_exercise_landmarks(exercise_type: str, phase_t: float, mode: str) -> LandmarkMap:
    builders = {
        "squat": _build_squat_landmarks,
        "pushup": _build_pushup_landmarks,
        "curl": _build_curl_landmarks,
        "jumping_jack": _build_jumping_jack_landmarks,
        "plank": _build_plank_landmarks,
    }
    return builders.get(exercise_type, _build_squat_landmarks)(phase_t, mode)


def generate_demo_exercise_sequence(
    exercise_type: str, fps: int = 25
) -> List[Tuple[np.ndarray, LandmarkMap]]:
    """生成 5 组演示帧序列（含标准动作 + 典型错姿 + 高斯传感抖动噪声）。"""
    rng = np.random.default_rng(seed=2026)
    plans = {
        "squat": ["good", "good", "shallow", "lean", "good"],
        "pushup": ["good", "good", "shallow", "sag", "good"],
        "curl": ["good", "good", "incomplete", "swing", "good"],
        "jumping_jack": ["good", "good", "low_arm", "narrow_foot", "good"],
        "plank": ["good", "good", "sag", "pike", "good"],
    }
    seq_plan = plans.get(exercise_type, plans["squat"])
    front_view = exercise_type == "jumping_jack"

    backdrop = _draw_studio_backdrop(640, 480)
    frames_per_rep = int(fps * (2.5 if exercise_type == "plank" else 2.0))
    rest_frames = 0 if exercise_type == "plank" else int(fps * 0.35)

    result: List[Tuple[np.ndarray, LandmarkMap]] = []

    def _add_frame(clean_lm: LandmarkMap) -> None:
        frame = backdrop.copy()
        _render_mannequin(frame, clean_lm, front_view=front_view)
        noisy_lm: LandmarkMap = {}
        for k, (x, y, c) in clean_lm.items():
            nx = float(np.clip(x + rng.normal(0.0, 0.0045), 0.02, 0.98))
            ny = float(np.clip(y + rng.normal(0.0, 0.0045), 0.02, 0.98))
            noisy_lm[k] = (nx, ny, c)
        result.append((frame, noisy_lm))

    for _ in range(rest_frames):
        _add_frame(_build_exercise_landmarks(exercise_type, 0.0, "good"))

    for mode in seq_plan:
        for i in range(frames_per_rep):
            t = _smoothstep(i / max(frames_per_rep - 1, 1))
            _add_frame(_build_exercise_landmarks(exercise_type, t, mode))
        for _ in range(rest_frames):
            _add_frame(_build_exercise_landmarks(exercise_type, 0.0, "good"))

    return result
