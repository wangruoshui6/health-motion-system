from datetime import date, timedelta
import json
import math
import numpy as np
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.engines.physiology.anomaly_detector import detect_health_anomalies
from app.engines.physiology.gpx_parser import generate_sample_gpx_bytes, parse_gpx_content
from app.engines.physiology.training_load import (
    calc_banister_trimp,
    calc_karvonen_zones,
    compute_atl_ctl_tsb_series,
)
from app.models.health_metric import DietRecord, HealthDailyMetric
from app.models.load_alert import HealthAlertLog, TrainingLoadDaily
from app.models.user import SysUser
from app.models.workout_track import WorkoutTrackPoint, WorkoutTrackSession


def ensure_seed_data(db: Session) -> SysUser:
    """首次启动自动初始化演示账号与 28 天真实感多源健康数据集（幂等）。"""
    user = db.query(SysUser).filter(SysUser.username == "demo").first()
    if not user:
        user = SysUser(
            username="demo",
            nickname="王同学（毕业设计演示）",
            password_hash=hash_password("demo123"),
            gender="male",
            age=22,
            height_cm=176.0,
            weight_kg=69.2,
            resting_hr=59,
            max_hr=198,
            activity_level="moderate",
            target_goal="fat_loss",
        )
        db.add(user)
        db.commit()
        db.refresh(user)

    has_metrics = (
        db.query(HealthDailyMetric)
        .filter(HealthDailyMetric.user_id == user.id)
        .count()
        > 0
    )
    if not has_metrics:
        populate_fitbit_replay_data(db, user)

    has_tracks = (
        db.query(WorkoutTrackSession)
        .filter(WorkoutTrackSession.user_id == user.id)
        .count()
        > 0
    )
    if not has_tracks:
        import_sample_gpx_for_user(db, user)

    has_diet = (
        db.query(DietRecord).filter(DietRecord.user_id == user.id).count() > 0
    )
    if not has_diet:
        today = date.today()
        samples = [
            ("breakfast", "燕麦片（干）", 60, 226, 9.0, 40.2, 4.0),
            ("breakfast", "水煮鸡蛋", 100, 144, 13.3, 1.1, 8.8),
            ("lunch", "糙米饭", 180, 200, 4.7, 41.4, 1.6),
            ("lunch", "水煮鸡胸肉", 180, 239, 44.3, 0.9, 5.4),
            ("lunch", "白灼西兰花", 150, 51, 4.2, 9.9, 0.6),
            ("dinner", "清蒸虾仁", 160, 149, 31.2, 1.3, 1.8),
            ("dinner", "紫薯（蒸）", 180, 148, 2.9, 34.2, 0.4),
        ]
        for meal, name, grams, kcal, p, c, f in samples:
            db.add(
                DietRecord(
                    user_id=user.id,
                    record_date=today,
                    meal_type=meal,
                    food_name=name,
                    grams=grams,
                    calories=kcal,
                    protein_g=p,
                    carbs_g=c,
                    fat_g=f,
                )
            )
        db.commit()

    return user


def populate_fitbit_replay_data(db: Session, user: SysUser) -> int:
    """
    载入/重置 28 天模拟 Fitbit 公开穿戴数据集（含 2 个典型过度训练与睡眠断崖异常段），
    并自动同步计算 Banister ATL/CTL/TSB 负荷曲线与孤立森林预警。
    """
    db.query(HealthDailyMetric).filter(HealthDailyMetric.user_id == user.id).delete()
    db.query(TrainingLoadDaily).filter(TrainingLoadDaily.user_id == user.id).delete()
    db.query(HealthAlertLog).filter(HealthAlertLog.user_id == user.id).delete()
    db.commit()

    rng = np.random.default_rng(seed=42)
    today = date.today()
    daily_trimp_list = []
    anomaly_inputs = []

    for offset in range(27, -1, -1):
        d = today - timedelta(days=offset)
        idx = 27 - offset

        # 正常日常波动
        steps = int(rng.normal(8600, 1600))
        sleep = round(float(np.clip(rng.normal(7.45, 0.42), 6.2, 8.6)), 1)
        rhr = int(round(rng.normal(59.0, 1.5)))
        weight = round(70.4 - idx * 0.045 + float(rng.normal(0, 0.12)), 1)
        # 每周约 4 天有中高强度训练
        is_train = (idx % 7) in (0, 1, 3, 5)
        trimp = round(float(rng.uniform(46.0, 74.0)), 1) if is_train else round(float(rng.uniform(8.0, 18.0)), 1)
        cal_out = round(1920 + steps * 0.042 + trimp * 4.2, 0)
        cal_in = round(float(rng.normal(2050, 140)), 0)

        # 注入 2 个真实生理异常场景，验证 IsolationForest + EWMA 检测能力
        if offset == 9:
            # 异常场景 1：熬夜导致睡眠骤降 + 次日静息心率偏高
            sleep = 4.6
            rhr = 68
            steps = 4100
            trimp = 15.0
        elif offset == 2:
            # 异常场景 2：连续高强度训练叠加熬夜 -> 过度疲劳高危预警
            sleep = 5.0
            rhr = 72
            steps = 15800
            trimp = 128.5
            cal_out = 3080

        deep_sleep = round(sleep * float(rng.uniform(0.21, 0.27)), 1)
        metric = HealthDailyMetric(
            user_id=user.id,
            metric_date=d,
            steps=max(2000, steps),
            sleep_hours=sleep,
            deep_sleep_hours=deep_sleep,
            avg_resting_hr=rhr,
            weight_kg=weight,
            calories_in=cal_in,
            calories_out=cal_out,
            data_source="fitbit_replay",
        )
        db.add(metric)
        daily_trimp_list.append({"load_date": d, "daily_trimp": trimp})
        anomaly_inputs.append(
            {
                "metric_date": d,
                "avg_resting_hr": rhr,
                "sleep_hours": sleep,
                "daily_trimp": trimp,
                "steps": max(2000, steps),
            }
        )

    load_series = compute_atl_ctl_tsb_series(daily_trimp_list)
    for row in load_series:
        db.add(TrainingLoadDaily(user_id=user.id, **row))

    alerts = detect_health_anomalies(anomaly_inputs)
    for al in alerts:
        db.add(HealthAlertLog(user_id=user.id, **al))

    db.commit()
    return len(daily_trimp_list)


def import_sample_gpx_for_user(db: Session, user: SysUser) -> WorkoutTrackSession:
    """解析并入库内置 5.2km GPX 跑步样例。"""
    gpx_bytes = generate_sample_gpx_bytes()
    parsed = parse_gpx_content(gpx_bytes)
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
        source_file="sample_olympic_5k.gpx",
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
    return session
