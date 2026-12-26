from datetime import date
import json
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.core.seed import import_sample_gpx_for_user
from app.engines.physiology.gpx_parser import parse_gpx_content
from app.engines.physiology.training_load import (
    calc_aerobic_decoupling,
    calc_banister_trimp,
    calc_karvonen_zones,
    compute_atl_ctl_tsb_series,
)
from app.models.load_alert import TrainingLoadDaily
from app.models.user import SysUser
from app.models.workout_track import WorkoutTrackPoint, WorkoutTrackSession

router = APIRouter(prefix="/api/track", tags=["户外轨迹与运动负荷引擎"])


def _serialize_track(t: WorkoutTrackSession, include_points: bool = False) -> dict:
    out = {
        "id": t.id,
        "title": t.title,
        "sport_type": t.sport_type,
        "source_file": t.source_file,
        "distance_km": t.distance_km,
        "duration_sec": t.duration_sec,
        "avg_pace_min_km": t.avg_pace_min_km,
        "avg_hr": t.avg_hr,
        "max_hr": t.max_hr,
        "elevation_gain_m": t.elevation_gain_m,
        "trimp_score": t.trimp_score,
        "calories_burned": t.calories_burned,
        "raw_point_count": t.raw_point_count,
        "simplified_point_count": t.simplified_point_count,
        "compression_pct": round(
            (1.0 - t.simplified_point_count / max(t.raw_point_count, 1)) * 100.0, 1
        ),
        "hr_zones": json.loads(t.hr_zones_json or "{}"),
        "start_time": t.start_time.isoformat() if t.start_time else "",
    }
    if include_points:
        pts = sorted(t.points, key=lambda x: x.seq_index)
        pts_list = [
            {
                "seq": p.seq_index,
                "lat": p.lat,
                "lng": p.lng,
                "elevation": p.elevation,
                "heart_rate": p.heart_rate,
                "pace_min_km": p.pace_min_km,
                "distance_acc_km": p.distance_acc_km,
                "elapsed_sec": p.elapsed_sec,
            }
            for p in pts
        ]
        out["points"] = pts_list
        out["aerobic_metrics"] = calc_aerobic_decoupling(pts_list)
    return out


def _recompute_user_load_curve(db: Session, user: SysUser, add_trimp_today: float = 0.0):
    rows = (
        db.query(TrainingLoadDaily)
        .filter(TrainingLoadDaily.user_id == user.id)
        .order_by(TrainingLoadDaily.load_date.asc())
        .all()
    )
    if not rows:
        return
    if add_trimp_today > 0:
        today = date.today()
        today_row = next((r for r in rows if r.load_date == today), rows[-1])
        today_row.daily_trimp = round(today_row.daily_trimp + add_trimp_today, 1)

    recomputed = compute_atl_ctl_tsb_series(
        [{"load_date": r.load_date, "daily_trimp": r.daily_trimp} for r in rows]
    )
    for row, calc in zip(rows, recomputed):
        row.atl_7d = calc["atl_7d"]
        row.ctl_42d = calc["ctl_42d"]
        row.tsb_balance = calc["tsb_balance"]
        row.fatigue_status = calc["fatigue_status"]
    db.commit()


@router.post("/import-gpx")
async def import_gpx_file(
    file: UploadFile = File(...),
    user: SysUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    content = await file.read()
    try:
        parsed = parse_gpx_content(content)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"GPX 文件解析失败：{exc}") from exc

    trimp = calc_banister_trimp(
        duration_sec=parsed["duration_sec"],
        avg_hr=parsed["avg_hr"],
        resting_hr=user.resting_hr,
        max_hr=user.max_hr,
        gender=user.gender,
    )
    zones = calc_karvonen_zones(
        parsed["all_hrs"], resting_hr=user.resting_hr, max_hr=user.max_hr
    )
    calories = round(parsed["distance_km"] * user.weight_kg * 1.036, 1)

    session = WorkoutTrackSession(
        user_id=user.id,
        title=parsed["title"],
        sport_type="running",
        source_file=file.filename or "upload.gpx",
        distance_km=parsed["distance_km"],
        duration_sec=parsed["duration_sec"],
        avg_pace_min_km=parsed["avg_pace_min_km"],
        avg_hr=parsed["avg_hr"],
        max_hr=parsed["max_hr"],
        elevation_gain_m=parsed["elevation_gain_m"],
        trimp_score=trimp,
        calories_burned=calories,
        raw_point_count=parsed["raw_point_count"],
        simplified_point_count=parsed["simplified_point_count"],
        hr_zones_json=json.dumps(zones, ensure_ascii=False),
        start_time=parsed["start_time"],
    )
    db.add(session)
    db.flush()
    for pt in parsed["points"]:
        db.add(WorkoutTrackPoint(track_id=session.id, **pt))
    db.commit()
    db.refresh(session)

    _recompute_user_load_curve(db, user, add_trimp_today=trimp)
    return _serialize_track(session, include_points=True)


@router.post("/import-sample")
def import_sample_track(
    user: SysUser = Depends(get_current_user), db: Session = Depends(get_db)
):
    session = import_sample_gpx_for_user(db, user)
    _recompute_user_load_curve(db, user, add_trimp_today=session.trimp_score * 0.5)
    return _serialize_track(session, include_points=True)


@router.get("/sessions")
def list_tracks(
    user: SysUser = Depends(get_current_user), db: Session = Depends(get_db)
):
    rows = (
        db.query(WorkoutTrackSession)
        .filter(WorkoutTrackSession.user_id == user.id)
        .order_by(WorkoutTrackSession.created_at.desc())
        .limit(20)
        .all()
    )
    return [_serialize_track(r, include_points=False) for r in rows]


@router.get("/sessions/{track_id}")
def get_track_detail(
    track_id: int,
    user: SysUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = (
        db.query(WorkoutTrackSession)
        .filter(
            WorkoutTrackSession.id == track_id,
            WorkoutTrackSession.user_id == user.id,
        )
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="轨迹记录不存在")
    return _serialize_track(row, include_points=True)


@router.get("/training-load")
def get_training_load_series(
    user: SysUser = Depends(get_current_user), db: Session = Depends(get_db)
):
    rows = (
        db.query(TrainingLoadDaily)
        .filter(TrainingLoadDaily.user_id == user.id)
        .order_by(TrainingLoadDaily.load_date.asc())
        .all()
    )
    return [
        {
            "load_date": r.load_date.isoformat(),
            "daily_trimp": r.daily_trimp,
            "atl_7d": r.atl_7d,
            "ctl_42d": r.ctl_42d,
            "tsb_balance": r.tsb_balance,
            "fatigue_status": r.fatigue_status,
        }
        for r in rows
    ]
