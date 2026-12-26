import base64
from datetime import date
import json
from pathlib import Path
import time
import uuid
import cv2
import numpy as np
from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import UPLOAD_DIR
from app.core.database import get_db
from app.core.security import get_current_user
from app.engines.pose.analyzers import SUPPORTED_EXERCISES, create_analyzer
from app.engines.pose.detector import get_pose_detector
from app.engines.pose.pipeline import run_video_pose_analysis
from app.engines.pose.smoothing import PoseLandmarkSmoother
from app.models.health_metric import HealthDailyMetric
from app.models.pose_session import PoseAnalysisSession, PoseErrorDetail
from app.models.user import SysUser

router = APIRouter(prefix="/api/pose", tags=["视觉运动姿态分析引擎"])


class DemoPoseRequest(BaseModel):
    exercise_type: str = "squat"  # squat / pushup / curl


def _save_pose_result(
    db: Session,
    user: SysUser,
    result: dict,
    source_mode: str,
    raw_video_url: str = "",
) -> PoseAnalysisSession:
    session = PoseAnalysisSession(
        user_id=user.id,
        exercise_type=result["exercise_type"],
        source_mode=source_mode,
        raw_video_url=raw_video_url,
        rendered_video_url=result["rendered_video_url"],
        duration_sec=result["duration_sec"],
        fps=result["fps"],
        total_reps=result["total_reps"],
        valid_reps=result["valid_reps"],
        invalid_reps=result["invalid_reps"],
        dtw_score=result["dtw_score"],
        jitter_reduction_pct=result["jitter_reduction_pct"],
        calories_burned=result["calories_burned"],
        detector_backend=result["detector_backend"],
        angle_series_json=result["angle_series_json"],
        rep_scores_json=result["rep_scores_json"],
        summary_text=result["summary_text"],
    )
    db.add(session)
    db.flush()

    for err in result["errors"]:
        db.add(PoseErrorDetail(session_id=session.id, **err))

    # 联动个人健康管理：将本次运动有效消耗自动累加到今日热量消耗
    today = date.today()
    today_metric = (
        db.query(HealthDailyMetric)
        .filter(
            HealthDailyMetric.user_id == user.id,
            HealthDailyMetric.metric_date == today,
        )
        .first()
    )
    if today_metric:
        today_metric.calories_out = round(
            (today_metric.calories_out or 0.0) + result["calories_burned"], 1
        )
    db.commit()
    db.refresh(session)
    return session


def _serialize_pose_session(s: PoseAnalysisSession, include_series: bool = True) -> dict:
    label_map = {
        "squat": "标准深蹲",
        "pushup": "标准俯卧撑",
        "curl": "标准哑铃弯举",
        "jumping_jack": "标准开合跳",
        "plank": "标准平板支撑",
    }
    data = {
        "id": s.id,
        "exercise_type": s.exercise_type,
        "exercise_label": label_map.get(s.exercise_type, s.exercise_type),
        "source_mode": s.source_mode,
        "rendered_video_url": s.rendered_video_url,
        "duration_sec": s.duration_sec,
        "fps": s.fps,
        "total_reps": s.total_reps,
        "valid_reps": s.valid_reps,
        "invalid_reps": s.invalid_reps,
        "dtw_score": s.dtw_score,
        "jitter_reduction_pct": s.jitter_reduction_pct,
        "calories_burned": s.calories_burned,
        "detector_backend": s.detector_backend,
        "summary_text": s.summary_text,
        "created_at": s.created_at.isoformat() if s.created_at else "",
        "errors": [
            {
                "id": e.id,
                "rep_index": e.rep_index,
                "timestamp_sec": e.timestamp_sec,
                "error_code": e.error_code,
                "error_name": e.error_name,
                "measured_value": e.measured_value,
                "threshold_value": e.threshold_value,
                "unit": e.unit,
                "severity": e.severity,
                "snapshot_url": e.snapshot_url,
                "suggestion": e.suggestion,
            }
            for e in s.errors
        ],
    }
    if include_series:
        data["angle_series"] = json.loads(s.angle_series_json or "[]")
        data["rep_scores"] = json.loads(s.rep_scores_json or "[]")
    return data


@router.get("/engine-status")
def get_pose_engine_status():
    det = get_pose_detector()
    return {"ready": det.is_ready, "backend": det.backend_name}


@router.post("/analyze-demo")
async def analyze_demo_video(
    req: DemoPoseRequest,
    user: SysUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    一键运行内置生物力学仿真示例（含 3 次标准 + 2 次刻意错姿，完整走真实滤波/FSM/DTW/H.264 渲染管线），
    便于无本地视频时直观演示系统核心能力。
    """
    if req.exercise_type not in (*SUPPORTED_EXERCISES, "auto"):
        raise HTTPException(status_code=400, detail="仅支持 squat / pushup / curl / jumping_jack / plank / auto")

    result = await run_in_threadpool(
        run_video_pose_analysis,
        exercise_type=req.exercise_type,
        user_weight_kg=user.weight_kg,
        use_demo_sim=True,
    )
    saved = _save_pose_result(db, user, result, source_mode="demo_sim")
    out = _serialize_pose_session(saved, include_series=True)
    out["auto_classified"] = result.get("auto_classified", False)
    out["auto_probabilities"] = result.get("auto_probabilities", {})
    out["valid_hold_sec"] = result.get("valid_hold_sec")
    out["total_hold_sec"] = result.get("total_hold_sec")
    return out


@router.post("/analyze-video")
async def analyze_uploaded_video(
    exercise_type: str = Form("squat"),
    file: UploadFile = File(...),
    user: SysUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """上传真实运动视频（MP4/MOV/AVI），使用真实人体姿态检测模型进行逐帧评估与错姿抓拍。"""
    if exercise_type not in (*SUPPORTED_EXERCISES, "auto"):
        raise HTTPException(status_code=400, detail="仅支持 squat / pushup / curl / jumping_jack / plank / auto")

    suffix = Path(file.filename or "video.mp4").suffix.lower() or ".mp4"
    if suffix not in (".mp4", ".mov", ".avi", ".mkv", ".webm"):
        raise HTTPException(status_code=400, detail="请上传常见视频格式（MP4/MOV/AVI/WebM）")

    raw_name = f"upload_{exercise_type}_{uuid.uuid4().hex[:8]}{suffix}"
    save_path = UPLOAD_DIR / raw_name
    content = await file.read()
    with open(save_path, "wb") as f:
        f.write(content)

    try:
        # 放入线程池执行，绝不阻塞 FastAPI 主事件循环与其他并发请求
        result = await run_in_threadpool(
            run_video_pose_analysis,
            exercise_type=exercise_type,
            user_weight_kg=user.weight_kg,
            video_path=save_path,
            use_demo_sim=False,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"视频姿态分析失败：{exc}") from exc

    saved = _save_pose_result(
        db, user, result, source_mode="upload", raw_video_url=f"/media/uploads/{raw_name}"
    )
    out = _serialize_pose_session(saved, include_series=True)
    out["auto_classified"] = result.get("auto_classified", False)
    out["auto_probabilities"] = result.get("auto_probabilities", {})
    out["valid_hold_sec"] = result.get("valid_hold_sec")
    out["total_hold_sec"] = result.get("total_hold_sec")
    return out


@router.get("/sessions")
def list_pose_sessions(
    user: SysUser = Depends(get_current_user), db: Session = Depends(get_db)
):
    rows = (
        db.query(PoseAnalysisSession)
        .filter(PoseAnalysisSession.user_id == user.id)
        .order_by(PoseAnalysisSession.created_at.desc())
        .limit(20)
        .all()
    )
    return [_serialize_pose_session(r, include_series=False) for r in rows]


@router.get("/sessions/{session_id}")
def get_pose_session_detail(
    session_id: int,
    user: SysUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = (
        db.query(PoseAnalysisSession)
        .filter(
            PoseAnalysisSession.id == session_id,
            PoseAnalysisSession.user_id == user.id,
        )
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="分析记录不存在")
    return _serialize_pose_session(row, include_series=True)


@router.delete("/sessions/{session_id}")
def delete_pose_session(
    session_id: int,
    user: SysUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = (
        db.query(PoseAnalysisSession)
        .filter(
            PoseAnalysisSession.id == session_id,
            PoseAnalysisSession.user_id == user.id,
        )
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="分析记录不存在")
    db.delete(row)
    db.commit()
    return {"ok": True}


@router.websocket("/ws/realtime")
async def realtime_webcam_pose(websocket: WebSocket):
    """
    实时摄像头 WebSocket 姿态检测接口：
    前端定时发送 base64 JPEG 帧，后端实时返回骨骼点坐标、当前关节角度、FSM 计数与即时纠错提示。
    """
    await websocket.accept()
    exercise_type = websocket.query_params.get("exercise_type", "squat")
    analyzer = create_analyzer(exercise_type)
    smoother = PoseLandmarkSmoother(min_cutoff=1.4, beta=0.03)
    detector = get_pose_detector()
    start_t = time.perf_counter()
    frame_idx = 0

    try:
        while True:
            raw_msg = await websocket.receive_text()
            payload = json.loads(raw_msg)
            if payload.get("action") == "reset":
                exercise_type = payload.get("exercise_type", exercise_type)
                analyzer = create_analyzer(exercise_type)
                smoother = PoseLandmarkSmoother(min_cutoff=1.4, beta=0.03)
                frame_idx = 0
                await websocket.send_json({"type": "reset_ok", "exercise_type": exercise_type})
                continue

            img_b64 = payload.get("frame", "")
            if "," in img_b64:
                img_b64 = img_b64.split(",", 1)[1]
            img_bytes = base64.b64decode(img_b64)
            np_arr = np.frombuffer(img_bytes, dtype=np.uint8)
            frame = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
            if frame is None:
                continue

            ts = time.perf_counter() - start_t
            frame_idx += 1
            raw_lm = await run_in_threadpool(detector.detect, frame)
            if not raw_lm:
                await websocket.send_json(
                    {
                        "type": "result",
                        "detected": False,
                        "backend": detector.backend_name,
                        "hud_hint": "未检测到完整人体，请后退一步使全身入镜",
                    }
                )
                continue

            smooth_lm = smoother.smooth(raw_lm, ts)
            ev = analyzer.update(smooth_lm, frame_idx, ts)
            await websocket.send_json(
                {
                    "type": "result",
                    "detected": True,
                    "backend": detector.backend_name,
                    "landmarks": {
                        k: [round(v[0], 4), round(v[1], 4), round(v[2], 2)]
                        for k, v in smooth_lm.items()
                    },
                    "primary_angle": ev.primary_angle,
                    "secondary_angle": ev.secondary_angle,
                    "phase": ev.phase,
                    "rep_count": ev.rep_count,
                    "valid_reps": ev.valid_reps,
                    "dtw_score": analyzer.overall_dtw_score(),
                    "active_errors": ev.active_errors,
                    "highlight_joints": ev.highlight_joints,
                    "hud_hint": ev.hud_hint,
                }
            )
    except WebSocketDisconnect:
        return
