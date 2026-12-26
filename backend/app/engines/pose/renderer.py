from pathlib import Path
import subprocess
from typing import Dict, List, Tuple
import cv2
import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from app.engines.pose.analyzers.base import FrameEvaluation, LandmarkMap

SKELETON_EDGES: List[Tuple[str, str]] = [
    ("left_shoulder", "right_shoulder"),
    ("left_shoulder", "left_elbow"),
    ("left_elbow", "left_wrist"),
    ("right_shoulder", "right_elbow"),
    ("right_elbow", "right_wrist"),
    ("left_shoulder", "left_hip"),
    ("right_shoulder", "right_hip"),
    ("left_hip", "right_hip"),
    ("left_hip", "left_knee"),
    ("left_knee", "left_ankle"),
    ("right_hip", "right_knee"),
    ("right_knee", "right_ankle"),
]

_FONT_CACHE: Dict[int, ImageFont.FreeTypeFont | ImageFont.ImageFont] = {}


def _get_cn_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    if size in _FONT_CACHE:
        return _FONT_CACHE[size]
    candidates = [
        "C:/Windows/Fonts/msyh.ttc",
        "C:/Windows/Fonts/msyhbd.ttc",
        "C:/Windows/Fonts/simhei.ttf",
        "C:/Windows/Fonts/simsun.ttc",
    ]
    for path in candidates:
        if Path(path).exists():
            font = ImageFont.truetype(path, size=size)
            _FONT_CACHE[size] = font
            return font
    font = ImageFont.load_default()
    _FONT_CACHE[size] = font
    return font


def _draw_dashed_line(img, p1, p2, color, thickness=2, dash=10):
    dist = np.hypot(p2[0] - p1[0], p2[1] - p1[1])
    if dist < 1:
        return
    steps = max(1, int(dist / (dash * 2)))
    for i in range(steps + 1):
        t0 = i / (steps + 0.5)
        t1 = min(1.0, (i + 0.5) / (steps + 0.5))
        a = (int(p1[0] + (p2[0] - p1[0]) * t0), int(p1[1] + (p2[1] - p1[1]) * t0))
        b = (int(p1[0] + (p2[0] - p1[0]) * t1), int(p1[1] + (p2[1] - p1[1]) * t1))
        cv2.line(img, a, b, color, thickness, cv2.LINE_AA)


def _draw_ghost_reference(canvas: np.ndarray, pts_px: Dict[str, Tuple[int, int]], exercise_label: str) -> None:
    """绘制半透明标准几何参考线（幽灵基准线）：如平板支撑/俯卧撑的肩-髋-踝理想直线，深蹲的竖直躯干线。"""
    ghost_color = (245, 210, 90)  # BGR 淡天青参考线
    if "平板支撑" in exercise_label or "俯卧撑" in exercise_label:
        s = pts_px.get("left_shoulder") or pts_px.get("right_shoulder")
        a = pts_px.get("left_ankle") or pts_px.get("right_ankle")
        if s and a:
            _draw_dashed_line(canvas, s, a, ghost_color, thickness=2, dash=8)
    elif "深蹲" in exercise_label:
        h = pts_px.get("left_hip") or pts_px.get("right_hip")
        if h:
            _draw_dashed_line(canvas, h, (h[0], max(15, h[1] - 135)), ghost_color, thickness=2, dash=7)
    elif "开合跳" in exercise_label:
        ls, rs = pts_px.get("left_shoulder"), pts_px.get("right_shoulder")
        if ls and rs:
            mid_y = (ls[1] + rs[1]) // 2
            _draw_dashed_line(canvas, (ls[0] - 140, mid_y - 30), (rs[0] + 140, mid_y - 30), ghost_color, thickness=1, dash=9)


def draw_pose_overlay(
    frame_bgr: np.ndarray,
    landmarks: LandmarkMap | None,
    evaluation: FrameEvaluation | None,
    exercise_label: str,
    primary_label: str,
    secondary_label: str,
    timestamp_sec: float,
    valid_hold_sec: float | None = None,
) -> np.ndarray:
    """在视频帧上叠加骨骼连线（正常青绿色，错误红色高亮）、幽灵参考基准线与半透明中文 HUD。"""
    canvas = frame_bgr.copy()
    h, w = canvas.shape[:2]
    has_err = bool(evaluation and evaluation.active_errors)
    highlight_set = set(evaluation.highlight_joints) if evaluation else set()

    if landmarks:
        pts_px: Dict[str, Tuple[int, int]] = {}
        for name, (xn, yn, conf) in landmarks.items():
            if conf > 0.15:
                pts_px[name] = (int(xn * w), int(yn * h))

        # 幽灵参考基准线
        _draw_ghost_reference(canvas, pts_px, exercise_label)

        for a, b in SKELETON_EDGES:
            if a in pts_px and b in pts_px:
                is_err_edge = has_err and (a in highlight_set or b in highlight_set)
                color = (68, 68, 239) if is_err_edge else (129, 212, 16)
                thickness = 5 if is_err_edge else 3
                cv2.line(canvas, pts_px[a], pts_px[b], color, thickness, cv2.LINE_AA)

        for name, (px, py) in pts_px.items():
            if name == "nose":
                cv2.circle(canvas, (px, py), 6, (255, 255, 255), -1, cv2.LINE_AA)
                continue
            is_err_joint = has_err and name in highlight_set
            outer = (68, 68, 239) if is_err_joint else (235, 196, 38)
            cv2.circle(canvas, (px, py), 7 if is_err_joint else 5, outer, -1, cv2.LINE_AA)
            cv2.circle(canvas, (px, py), 3, (255, 255, 255), -1, cv2.LINE_AA)

    overlay = canvas.copy()
    cv2.rectangle(overlay, (14, 14), (295, 146), (18, 24, 38), -1)
    if has_err:
        cv2.rectangle(overlay, (14, h - 56), (w - 14, h - 14), (35, 28, 185), -1)
    else:
        cv2.rectangle(overlay, (14, h - 52), (w - 14, h - 14), (18, 24, 38), -1)
    cv2.addWeighted(overlay, 0.78, canvas, 0.22, 0, canvas)

    border_color = (68, 68, 239) if has_err else (212, 182, 6)
    cv2.rectangle(canvas, (14, 14), (295, 146), border_color, 1, cv2.LINE_AA)

    pil_img = Image.fromarray(cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB))
    draw = ImageDraw.Draw(pil_img)
    font_title = _get_cn_font(18)
    font_body = _get_cn_font(15)
    font_banner = _get_cn_font(15)

    draw.text((26, 22), f"动作：{exercise_label}", font=font_title, fill=(241, 245, 249))
    if evaluation:
        if valid_hold_sec is not None:
            draw.text(
                (26, 48),
                f"有效保持：{valid_hold_sec:.1f}s / 分段 {evaluation.rep_count}",
                font=font_body,
                fill=(52, 211, 153),
            )
        else:
            draw.text(
                (26, 48),
                f"计数：{evaluation.rep_count} 次（有效 {evaluation.valid_reps}）",
                font=font_body,
                fill=(52, 211, 153),
            )
        draw.text(
            (26, 72),
            f"{primary_label}：{evaluation.primary_angle:.1f}°",
            font=font_body,
            fill=(56, 189, 248),
        )
        draw.text(
            (26, 96),
            f"{secondary_label}：{evaluation.secondary_angle:.2f}",
            font=font_body,
            fill=(251, 191, 36) if has_err else (203, 213, 225),
        )
        draw.text(
            (26, 120),
            f"阶段：{evaluation.phase}   T={timestamp_sec:.1f}s",
            font=font_body,
            fill=(148, 163, 184),
        )
        banner_text = (
            f"[纠错预警] {evaluation.hud_hint}"
            if has_err
            else f"[姿态正常] {evaluation.hud_hint}"
        )
        banner_color = (255, 255, 255) if has_err else (110, 231, 183)
        draw.text((26, h - 44), banner_text, font=font_banner, fill=banner_color)
    else:
        draw.text((26, 56), "未检测到人体骨骼，请调整机位", font=font_body, fill=(248, 113, 113))

    return cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGB2BGR)


def transcode_to_h264(input_mp4: Path, output_mp4: Path) -> bool:
    """使用 imageio-ffmpeg 内置 FFmpeg 转码为浏览器原生可播放的 H.264 MP4。"""
    try:
        ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
        cmd = [
            ffmpeg_exe,
            "-y",
            "-i",
            str(input_mp4),
            "-vcodec",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-preset",
            "fast",
            "-crf",
            "24",
            "-movflags",
            "+faststart",
            str(output_mp4),
        ]
        res = subprocess.run(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120
        )
        return res.returncode == 0 and output_mp4.exists()
    except Exception:
        return False
