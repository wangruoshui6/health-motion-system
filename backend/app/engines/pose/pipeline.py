from dataclasses import replace
import json
from pathlib import Path
from typing import Any, Dict, List
import uuid
import cv2

from app.core.config import PROCESSED_DIR, SNAPSHOT_DIR
from app.engines.pose.analyzers import SUPPORTED_EXERCISES, create_analyzer
from app.engines.pose.classifier import get_exercise_classifier
from app.engines.pose.demo_simulator import generate_demo_exercise_sequence
from app.engines.pose.detector import get_pose_detector
from app.engines.pose.dtw_scorer import load_standard_templates
from app.engines.pose.renderer import draw_pose_overlay, transcode_to_h264
from app.engines.pose.smoothing import PoseLandmarkSmoother


def _estimate_exercise_calories(
    exercise_type: str, valid_reps: int, duration_sec: float, weight_kg: float
) -> float:
    templates = load_standard_templates()
    mets = float(templates.get(exercise_type, {}).get("mets", 5.0))
    active_hours = max(duration_sec, valid_reps * 2.5) / 3600.0
    return round(mets * weight_kg * active_hours * 1.15, 1)


def _build_summary_text(
    exercise_type: str,
    exercise_label: str,
    total_reps: int,
    valid_reps: int,
    dtw_score: float,
    errors: List[Dict[str, Any]],
    auto_classified: bool = False,
    valid_hold_sec: float | None = None,
    total_hold_sec: float | None = None,
) -> str:
    prefix = f"[自动识别为{exercise_label}] " if auto_classified else ""
    if exercise_type == "plank" and total_hold_sec is not None:
        ratio = round((valid_hold_sec or 0.0) / max(total_hold_sec, 0.1) * 100.0, 1)
        err_names = list(dict.fromkeys(e["error_name"] for e in errors))
        if not err_names:
            return (
                f"{prefix}平板支撑总时长 {total_hold_sec:.1f}s，标准有效保持 {valid_hold_sec:.1f}s"
                f"（稳定率 {ratio}%），综合评分 {dtw_score} 分，核心稳定性优秀。"
            )
        return (
            f"{prefix}平板支撑总时长 {total_hold_sec:.1f}s，有效保持 {valid_hold_sec:.1f}s"
            f"（稳定率 {ratio}%），综合评分 {dtw_score} 分。检测到代偿问题：{'、'.join(err_names)}。"
        )

    if total_reps == 0:
        return f"{prefix}本次{exercise_label}视频未检测到完整动作周期，请确保全身入镜并采用标准机位。"
    err_names = list(dict.fromkeys(e["error_name"] for e in errors))
    if not err_names:
        return (
            f"{prefix}本次完成 {total_reps} 次{exercise_label}，全部达标（有效率 100%），"
            f"DTW 综合标准度 {dtw_score} 分，动作轨迹与节奏控制优秀。"
        )
    return (
        f"{prefix}本次尝试 {total_reps} 次{exercise_label}，其中标准有效 {valid_reps} 次、"
        f"存在偏差 {total_reps - valid_reps} 次，DTW 综合评分 {dtw_score} 分。"
        f"主要需纠正问题：{'、'.join(err_names)}。"
    )


def run_video_pose_analysis(
    exercise_type: str,
    user_weight_kg: float,
    video_path: Path | None = None,
    use_demo_sim: bool = False,
) -> Dict[str, Any]:
    """
    执行完整的视觉运动分析流水线（支持 5 大动作 + auto 自动分类识别）：
    读取视频/仿真帧 -> YOLOv8n-Pose 骨骼检测 -> [可选 RandomForest 自动识别动作] ->
    One-Euro Filter 去抖 -> FSM 计数或静态计时 -> DTW 评分 -> 红框错姿回溯抓拍 -> H.264 转码。
    """
    session_uid = uuid.uuid4().hex[:10]
    smoother = PoseLandmarkSmoother(min_cutoff=1.8, beta=0.45)

    angle_series: List[Dict[str, Any]] = []
    captured_errors: List[Dict[str, Any]] = []
    frame_buffer: Dict[int, Any] = {}

    detector_backend = "biomechanical_demo_sim"
    fps = 25.0
    width, height = 640, 480
    cached_frames: List[Any] = []

    if use_demo_sim or video_path is None:
        sim_type = exercise_type if exercise_type in SUPPORTED_EXERCISES else "squat"
        demo_frames = generate_demo_exercise_sequence(sim_type, fps=int(fps))
        height, width = demo_frames[0][0].shape[:2]
        cached_frames = list(demo_frames)
    else:
        detector = get_pose_detector()
        detector.ensure_ready()
        detector_backend = detector.backend_name
        cap = cv2.VideoCapture(str(video_path))
        if not cap.isOpened():
            raise ValueError("无法打开上传的视频文件，请检查视频格式（推荐 MP4/MOV）。")
        src_fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        if src_fps < 5 or src_fps > 120:
            src_fps = 25.0
        frame_stride = max(1, int(round(src_fps / 15.0)))
        fps = src_fps / frame_stride

        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)) or 640
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)) or 480
        if width > 640:
            scale = 640.0 / width
            width = 640
            height = int(height * scale)
        width = width - (width % 2)
        height = height - (height % 2)

        out_idx = 0
        raw_idx = 0
        while out_idx < 270:
            ok, frame = cap.read()
            if not ok:
                break
            if raw_idx % frame_stride != 0:
                raw_idx += 1
                continue
            raw_idx += 1
            if frame.shape[1] != width or frame.shape[0] != height:
                frame = cv2.resize(frame, (width, height))
            lm = detector.detect(frame)
            cached_frames.append((frame, lm))
            out_idx += 1
        cap.release()

    # 若选择 auto 模式，利用 RandomForest 自动分类器判定动作类型
    auto_classified = False
    auto_probs: Dict[str, float] = {}
    resolved_type = exercise_type
    if exercise_type == "auto":
        auto_classified = True
        lm_seq = [lm for _, lm in cached_frames if lm is not None]
        if len(lm_seq) >= 6:
            clf = get_exercise_classifier()
            resolved_type, auto_probs = clf.predict(lm_seq)
        else:
            resolved_type = "squat"
            auto_probs = {"squat": 100.0}

    if resolved_type not in SUPPORTED_EXERCISES:
        resolved_type = "squat"

    analyzer = create_analyzer(resolved_type)
    raw_mp4 = PROCESSED_DIR / f"{resolved_type}_{session_uid}_raw.mp4"
    final_mp4 = PROCESSED_DIR / f"{resolved_type}_{session_uid}.mp4"
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(raw_mp4), fourcc, fps, (width, height))

    frame_count = 0
    is_plank = resolved_type == "plank"

    for frame_idx, (frame_bgr, raw_lm) in enumerate(cached_frames):
        ts = frame_idx / fps
        frame_count += 1
        evaluation = None
        smooth_lm = None

        if raw_lm:
            raw_primary, _, _ = analyzer.compute_metrics(raw_lm)
            smooth_lm = smoother.smooth(raw_lm, ts)
            evaluation = analyzer.update(smooth_lm, frame_idx, ts)
            smoother.record_angle_pair(raw_primary, evaluation.primary_angle)

            if frame_idx % max(1, int(fps // 12)) == 0:
                angle_series.append(
                    {
                        "t": round(ts, 2),
                        "raw": round(raw_primary, 1),
                        "smooth": round(evaluation.primary_angle, 1),
                        "secondary": round(evaluation.secondary_angle, 2),
                        "phase": evaluation.phase,
                    }
                )

        hold_sec_val = getattr(analyzer, "valid_hold_sec", None) if is_plank else None
        rendered = draw_pose_overlay(
            frame_bgr=frame_bgr,
            landmarks=smooth_lm,
            evaluation=evaluation,
            exercise_label=analyzer.exercise_label,
            primary_label=analyzer.primary_label,
            secondary_label=analyzer.secondary_label,
            timestamp_sec=ts,
            valid_hold_sec=hold_sec_val,
        )
        writer.write(rendered)

        frame_buffer[frame_idx] = (frame_bgr, smooth_lm, evaluation, ts, hold_sec_val)
        if len(frame_buffer) > 85:
            oldest = min(frame_buffer.keys())
            del frame_buffer[oldest]

        if evaluation and evaluation.new_error_event:
            evt = evaluation.new_error_event
            snap_name = f"err_{resolved_type}_{session_uid}_r{evt.rep_index}_{evt.error_code}.jpg"
            snap_path = SNAPSHOT_DIR / snap_name
            buffered = frame_buffer.get(evt.frame_index)
            if buffered is not None:
                b_frame, b_lm, b_eval, b_ts, b_hold = buffered
                err_eval = (
                    replace(
                        b_eval,
                        active_errors=[evt.error_name],
                        highlight_joints=list(evt.highlight_joints),
                        hud_hint=f"{evt.error_name}（实测 {evt.measured_value}{evt.unit}）",
                    )
                    if b_eval is not None
                    else None
                )
                snap_frame = draw_pose_overlay(
                    frame_bgr=b_frame,
                    landmarks=b_lm,
                    evaluation=err_eval,
                    exercise_label=analyzer.exercise_label,
                    primary_label=analyzer.primary_label,
                    secondary_label=analyzer.secondary_label,
                    timestamp_sec=b_ts,
                    valid_hold_sec=b_hold,
                )
            else:
                snap_frame = rendered
            cv2.imwrite(str(snap_path), snap_frame)
            captured_errors.append(
                {
                    "rep_index": evt.rep_index,
                    "timestamp_sec": evt.timestamp_sec,
                    "error_code": evt.error_code,
                    "error_name": evt.error_name,
                    "measured_value": evt.measured_value,
                    "threshold_value": evt.threshold_value,
                    "unit": evt.unit,
                    "severity": evt.severity,
                    "snapshot_url": f"/media/snapshots/{snap_name}",
                    "suggestion": evt.suggestion,
                }
            )

    if hasattr(analyzer, "finalize"):
        analyzer.finalize()

    writer.release()

    if transcode_to_h264(raw_mp4, final_mp4):
        try:
            raw_mp4.unlink(missing_ok=True)
        except Exception:
            pass
        rendered_url = f"/media/processed/{final_mp4.name}"
    else:
        rendered_url = f"/media/processed/{raw_mp4.name}"

    duration_sec = round(frame_count / max(fps, 1.0), 1)
    dtw_score = analyzer.overall_dtw_score()
    jitter_pct = smoother.jitter_reduction_percent()
    calories = _estimate_exercise_calories(
        resolved_type, analyzer.valid_reps, duration_sec, user_weight_kg
    )
    rep_scores = [
        {
            "rep_index": r.rep_index,
            "is_valid": r.is_valid,
            "dtw_score": r.dtw_score,
            "min_primary_angle": r.min_primary_angle,
            "max_secondary_metric": r.max_secondary_metric,
            "error_codes": r.error_codes,
        }
        for r in analyzer.rep_summaries
    ]
    valid_hold_sec = round(getattr(analyzer, "valid_hold_sec", 0.0), 1) if is_plank else None
    total_hold_sec = round(getattr(analyzer, "total_hold_sec", 0.0), 1) if is_plank else None

    summary_text = _build_summary_text(
        resolved_type,
        analyzer.exercise_label,
        analyzer.total_reps,
        analyzer.valid_reps,
        dtw_score,
        captured_errors,
        auto_classified=auto_classified,
        valid_hold_sec=valid_hold_sec,
        total_hold_sec=total_hold_sec,
    )

    return {
        "exercise_type": resolved_type,
        "exercise_label": analyzer.exercise_label,
        "rendered_video_url": rendered_url,
        "duration_sec": duration_sec,
        "fps": round(fps, 1),
        "total_reps": analyzer.total_reps,
        "valid_reps": analyzer.valid_reps,
        "invalid_reps": analyzer.invalid_reps,
        "dtw_score": dtw_score,
        "jitter_reduction_pct": jitter_pct,
        "calories_burned": calories,
        "detector_backend": detector_backend,
        "angle_series_json": json.dumps(angle_series, ensure_ascii=False),
        "rep_scores_json": json.dumps(rep_scores, ensure_ascii=False),
        "summary_text": summary_text,
        "errors": captured_errors,
        "auto_classified": auto_classified,
        "auto_probabilities": auto_probs,
        "valid_hold_sec": valid_hold_sec,
        "total_hold_sec": total_hold_sec,
    }
