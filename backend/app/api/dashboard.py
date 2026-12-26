from datetime import timedelta
from fastapi import APIRouter, Depends
import numpy as np
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.engines.advisor.prescription import build_weekly_prescription
from app.engines.physiology.metabolism import compute_body_metrics
from app.models.health_metric import HealthDailyMetric
from app.models.load_alert import HealthAlertLog, TrainingLoadDaily
from app.models.pose_session import PoseAnalysisSession
from app.models.user import SysUser
from app.models.workout_track import WorkoutTrackSession

router = APIRouter(prefix="/api/dashboard", tags=["综合驾驶舱与健康周报"])


@router.get("/overview")
def get_dashboard_overview(
    user: SysUser = Depends(get_current_user), db: Session = Depends(get_db)
):
    body = compute_body_metrics(
        gender=user.gender,
        age=user.age,
        height_cm=user.height_cm,
        weight_kg=user.weight_kg,
        activity_level=user.activity_level,
        target_goal=user.target_goal,
    )

    metrics = (
        db.query(HealthDailyMetric)
        .filter(HealthDailyMetric.user_id == user.id)
        .order_by(HealthDailyMetric.metric_date.desc())
        .limit(28)
        .all()
    )
    metrics.reverse()
    metrics_14 = metrics[-14:]

    # 线性回归 (OLS) 预测未来 14 天体重趋势
    weight_forecast = []
    daily_slope_kg = 0.0
    if len(metrics) >= 7:
        xs = np.arange(len(metrics), dtype=float)
        ys = np.array([float(m.weight_kg) for m in metrics], dtype=float)
        slope, intercept = np.polyfit(xs, ys, 1)
        daily_slope_kg = round(float(slope), 4)
        last_d = metrics[-1].metric_date
        for step in range(1, 15):
            pred_d = last_d + timedelta(days=step)
            pred_w = round(float(intercept + slope * (len(metrics) - 1 + step)), 2)
            weight_forecast.append({"date": pred_d.isoformat(), "predicted_weight_kg": pred_w})

    latest_load = (
        db.query(TrainingLoadDaily)
        .filter(TrainingLoadDaily.user_id == user.id)
        .order_by(TrainingLoadDaily.load_date.desc())
        .first()
    )
    recent_poses = (
        db.query(PoseAnalysisSession)
        .filter(PoseAnalysisSession.user_id == user.id)
        .order_by(PoseAnalysisSession.created_at.desc())
        .limit(5)
        .all()
    )
    recent_tracks = (
        db.query(WorkoutTrackSession)
        .filter(WorkoutTrackSession.user_id == user.id)
        .order_by(WorkoutTrackSession.created_at.desc())
        .limit(3)
        .all()
    )
    unresolved_alerts = (
        db.query(HealthAlertLog)
        .filter(
            HealthAlertLog.user_id == user.id,
            HealthAlertLog.is_resolved == False,  # noqa: E712
        )
        .order_by(HealthAlertLog.metric_date.desc())
        .all()
    )

    latest_metric = metrics_14[-1] if metrics_14 else None
    latest_pose = recent_poses[0] if recent_poses else None

    return {
        "user": {
            "nickname": user.nickname,
            "weight_kg": user.weight_kg,
            "height_cm": user.height_cm,
            "resting_hr": user.resting_hr,
            "body_metrics": body,
        },
        "kpis": {
            "today_calories_in": latest_metric.calories_in if latest_metric else 0,
            "today_calories_out": latest_metric.calories_out if latest_metric else 0,
            "today_steps": latest_metric.steps if latest_metric else 0,
            "today_sleep": latest_metric.sleep_hours if latest_metric else 0,
            "latest_pose_score": latest_pose.dtw_score if latest_pose else None,
            "pose_session_count": db.query(PoseAnalysisSession)
            .filter(PoseAnalysisSession.user_id == user.id)
            .count(),
            "tsb_balance": latest_load.tsb_balance if latest_load else 0.0,
            "fatigue_status": latest_load.fatigue_status if latest_load else "数据积累中",
            "unresolved_alerts": len(unresolved_alerts),
        },
        "trend_14d": [
            {
                "date": m.metric_date.isoformat(),
                "weight_kg": m.weight_kg,
                "calories_in": m.calories_in,
                "calories_out": m.calories_out,
                "resting_hr": m.avg_resting_hr,
                "sleep_hours": m.sleep_hours,
                "steps": m.steps,
            }
            for m in metrics_14
        ],
        "weight_forecast": {
            "daily_slope_kg": daily_slope_kg,
            "weekly_delta_kg": round(daily_slope_kg * 7.0, 2),
            "points": weight_forecast,
        },
        "recent_poses": [
            {
                "id": p.id,
                "exercise_type": p.exercise_type,
                "total_reps": p.total_reps,
                "valid_reps": p.valid_reps,
                "dtw_score": p.dtw_score,
                "calories_burned": p.calories_burned,
                "error_count": len(p.errors),
                "created_at": p.created_at.isoformat() if p.created_at else "",
            }
            for p in recent_poses
        ],
        "recent_tracks": [
            {
                "id": t.id,
                "title": t.title,
                "distance_km": t.distance_km,
                "avg_pace_min_km": t.avg_pace_min_km,
                "avg_hr": t.avg_hr,
                "trimp_score": t.trimp_score,
            }
            for t in recent_tracks
        ],
        "top_alerts": [
            {
                "id": a.id,
                "metric_date": a.metric_date.isoformat() if a.metric_date else "",
                "title": a.title,
                "risk_level": a.risk_level,
                "anomaly_score": a.anomaly_score,
            }
            for a in unresolved_alerts[:3]
        ],
    }


@router.get("/weekly-report")
def get_weekly_report(
    user: SysUser = Depends(get_current_user), db: Session = Depends(get_db)
):
    body = compute_body_metrics(
        gender=user.gender,
        age=user.age,
        height_cm=user.height_cm,
        weight_kg=user.weight_kg,
        activity_level=user.activity_level,
        target_goal=user.target_goal,
    )
    metrics = (
        db.query(HealthDailyMetric)
        .filter(HealthDailyMetric.user_id == user.id)
        .order_by(HealthDailyMetric.metric_date.desc())
        .limit(7)
        .all()
    )
    latest_load = (
        db.query(TrainingLoadDaily)
        .filter(TrainingLoadDaily.user_id == user.id)
        .order_by(TrainingLoadDaily.load_date.desc())
        .first()
    )
    poses = (
        db.query(PoseAnalysisSession)
        .filter(PoseAnalysisSession.user_id == user.id)
        .order_by(PoseAnalysisSession.created_at.desc())
        .limit(10)
        .all()
    )
    alerts = (
        db.query(HealthAlertLog)
        .filter(
            HealthAlertLog.user_id == user.id,
            HealthAlertLog.is_resolved == False,  # noqa: E712
        )
        .all()
    )

    return build_weekly_prescription(
        body_metrics=body,
        recent_daily=[
            {
                "steps": m.steps,
                "sleep_hours": m.sleep_hours,
                "avg_resting_hr": m.avg_resting_hr,
                "calories_in": m.calories_in,
                "calories_out": m.calories_out,
            }
            for m in metrics
        ],
        latest_load=(
            {
                "tsb_balance": latest_load.tsb_balance,
                "fatigue_status": latest_load.fatigue_status,
            }
            if latest_load
            else None
        ),
        pose_sessions=[
            {
                "exercise_type": p.exercise_type,
                "dtw_score": p.dtw_score,
                "errors": [{"error_name": e.error_name} for e in p.errors],
            }
            for p in poses
        ],
        unresolved_alerts=[
            {"risk_level": a.risk_level, "title": a.title} for a in alerts
        ],
    )
