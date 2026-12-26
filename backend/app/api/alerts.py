from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.engines.physiology.anomaly_detector import detect_health_anomalies
from app.models.health_metric import HealthDailyMetric
from app.models.load_alert import HealthAlertLog, TrainingLoadDaily
from app.models.user import SysUser

router = APIRouter(prefix="/api/alerts", tags=["健康风险预警引擎"])


def _serialize_alert(a: HealthAlertLog) -> dict:
    return {
        "id": a.id,
        "metric_date": a.metric_date.isoformat() if a.metric_date else "",
        "alert_type": a.alert_type,
        "algorithm": a.algorithm,
        "anomaly_score": a.anomaly_score,
        "risk_level": a.risk_level,
        "title": a.title,
        "description": a.description,
        "suggestion": a.suggestion,
        "is_resolved": a.is_resolved,
        "created_at": a.created_at.isoformat() if a.created_at else "",
    }


@router.get("")
def list_alerts(
    user: SysUser = Depends(get_current_user), db: Session = Depends(get_db)
):
    rows = (
        db.query(HealthAlertLog)
        .filter(HealthAlertLog.user_id == user.id)
        .order_by(HealthAlertLog.metric_date.desc())
        .all()
    )
    return [_serialize_alert(r) for r in rows]


@router.post("/detect")
def run_anomaly_detection(
    user: SysUser = Depends(get_current_user), db: Session = Depends(get_db)
):
    """实时运行 Scikit-learn IsolationForest + EWMA 多维异常检测并刷新风险告警。"""
    metrics = (
        db.query(HealthDailyMetric)
        .filter(HealthDailyMetric.user_id == user.id)
        .order_by(HealthDailyMetric.metric_date.asc())
        .all()
    )
    loads = {
        r.load_date: r.daily_trimp
        for r in db.query(TrainingLoadDaily)
        .filter(TrainingLoadDaily.user_id == user.id)
        .all()
    }
    records = [
        {
            "metric_date": m.metric_date,
            "avg_resting_hr": m.avg_resting_hr,
            "sleep_hours": m.sleep_hours,
            "daily_trimp": loads.get(m.metric_date, 20.0),
            "steps": m.steps,
        }
        for m in metrics
    ]
    detected = detect_health_anomalies(records)

    db.query(HealthAlertLog).filter(HealthAlertLog.user_id == user.id).delete()
    saved = []
    for al in detected:
        obj = HealthAlertLog(user_id=user.id, **al)
        db.add(obj)
        saved.append(obj)
    db.commit()
    for obj in saved:
        db.refresh(obj)
    return {
        "detected_count": len(saved),
        "alerts": [_serialize_alert(x) for x in reversed(saved)],
    }


@router.patch("/{alert_id}/resolve")
def toggle_resolve_alert(
    alert_id: int,
    user: SysUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = (
        db.query(HealthAlertLog)
        .filter(HealthAlertLog.id == alert_id, HealthAlertLog.user_id == user.id)
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="告警记录不存在")
    row.is_resolved = not row.is_resolved
    db.commit()
    return _serialize_alert(row)
