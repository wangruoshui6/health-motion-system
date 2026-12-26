import csv
from datetime import date, datetime
import io
import json
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import DATA_DIR
from app.core.database import get_db
from app.core.security import get_current_user
from app.core.seed import populate_fitbit_replay_data
from app.models.health_metric import DietRecord, HealthDailyMetric
from app.models.user import SysUser

router = APIRouter(prefix="/api/health", tags=["个人健康档案与多源数据"])


class DailyMetricCreate(BaseModel):
    metric_date: date
    steps: int
    sleep_hours: float
    deep_sleep_hours: float = 1.6
    avg_resting_hr: int
    weight_kg: float
    calories_in: float = 2000.0
    calories_out: float = 2200.0


class DietRecordCreate(BaseModel):
    record_date: date | None = None
    meal_type: str = "lunch"
    food_name: str
    grams: float = 100.0


def _load_food_dict():
    with open(DATA_DIR / "food_nutrition.json", "r", encoding="utf-8") as f:
        return json.load(f)


@router.get("/metrics")
def list_daily_metrics(
    days: int = 28,
    user: SysUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(HealthDailyMetric)
        .filter(HealthDailyMetric.user_id == user.id)
        .order_by(HealthDailyMetric.metric_date.desc())
        .limit(days)
        .all()
    )
    rows.reverse()
    return [
        {
            "id": r.id,
            "metric_date": r.metric_date.isoformat(),
            "steps": r.steps,
            "sleep_hours": r.sleep_hours,
            "deep_sleep_hours": r.deep_sleep_hours,
            "avg_resting_hr": r.avg_resting_hr,
            "weight_kg": r.weight_kg,
            "calories_in": r.calories_in,
            "calories_out": r.calories_out,
            "data_source": r.data_source,
        }
        for r in rows
    ]


@router.post("/metrics")
def upsert_daily_metric(
    req: DailyMetricCreate,
    user: SysUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = (
        db.query(HealthDailyMetric)
        .filter(
            HealthDailyMetric.user_id == user.id,
            HealthDailyMetric.metric_date == req.metric_date,
        )
        .first()
    )
    if row:
        for k, v in req.model_dump().items():
            setattr(row, k, v)
        row.data_source = "manual"
    else:
        row = HealthDailyMetric(user_id=user.id, data_source="manual", **req.model_dump())
        db.add(row)
    user.weight_kg = req.weight_kg
    db.commit()
    db.refresh(row)
    return {"id": row.id, "metric_date": row.metric_date.isoformat(), "ok": True}


@router.post("/import-csv")
async def import_wearable_csv(
    file: UploadFile = File(...),
    user: SysUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """支持导入标准穿戴设备导出 CSV（列名兼容 date, steps, sleep_hours, resting_hr, weight_kg）。"""
    text = (await file.read()).decode("utf-8-sig", errors="ignore")
    reader = csv.DictReader(io.StringIO(text))
    imported = 0
    for row in reader:
        raw_date = row.get("date") or row.get("metric_date") or row.get("ActivityDate")
        if not raw_date:
            continue
        parsed_date = None
        for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%m/%d/%Y"):
            try:
                parsed_date = datetime.strptime(raw_date.strip(), fmt).date()
                break
            except ValueError:
                continue
        if not parsed_date:
            continue

        steps = int(float(row.get("steps") or row.get("TotalSteps") or 7500))
        sleep = float(row.get("sleep_hours") or row.get("SleepHours") or 7.3)
        rhr = int(float(row.get("resting_hr") or row.get("avg_resting_hr") or 60))
        weight = float(row.get("weight_kg") or user.weight_kg)
        cal_out = float(row.get("calories_out") or row.get("Calories") or (1900 + steps * 0.045))

        existing = (
            db.query(HealthDailyMetric)
            .filter(
                HealthDailyMetric.user_id == user.id,
                HealthDailyMetric.metric_date == parsed_date,
            )
            .first()
        )
        if existing:
            existing.steps = steps
            existing.sleep_hours = sleep
            existing.avg_resting_hr = rhr
            existing.weight_kg = weight
            existing.calories_out = cal_out
            existing.data_source = "csv_import"
        else:
            db.add(
                HealthDailyMetric(
                    user_id=user.id,
                    metric_date=parsed_date,
                    steps=steps,
                    sleep_hours=sleep,
                    deep_sleep_hours=round(sleep * 0.24, 1),
                    avg_resting_hr=rhr,
                    weight_kg=weight,
                    calories_in=2000.0,
                    calories_out=cal_out,
                    data_source="csv_import",
                )
            )
        imported += 1

    if imported == 0:
        raise HTTPException(
            status_code=400,
            detail="未识别到有效数据行，请确保 CSV 包含 date, steps, sleep_hours, resting_hr 列。",
        )
    db.commit()
    return {"imported_rows": imported, "ok": True}


@router.post("/replay-demo")
def replay_fitbit_demo(
    user: SysUser = Depends(get_current_user), db: Session = Depends(get_db)
):
    count = populate_fitbit_replay_data(db, user)
    return {"replayed_days": count, "ok": True}


@router.get("/foods")
def search_foods(keyword: str = ""):
    foods = _load_food_dict()
    if keyword.strip():
        kw = keyword.strip().lower()
        foods = [f for f in foods if kw in f["name"].lower() or kw in f["category"].lower()]
    return foods


@router.get("/diet")
def list_diet_records(
    record_date: date | None = None,
    user: SysUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    target_date = record_date or date.today()
    rows = (
        db.query(DietRecord)
        .filter(DietRecord.user_id == user.id, DietRecord.record_date == target_date)
        .order_by(DietRecord.created_at.desc())
        .all()
    )
    return [
        {
            "id": r.id,
            "record_date": r.record_date.isoformat(),
            "meal_type": r.meal_type,
            "food_name": r.food_name,
            "grams": r.grams,
            "calories": r.calories,
            "protein_g": r.protein_g,
            "carbs_g": r.carbs_g,
            "fat_g": r.fat_g,
        }
        for r in rows
    ]


@router.post("/diet")
def add_diet_record(
    req: DietRecordCreate,
    user: SysUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    foods = _load_food_dict()
    matched = next((f for f in foods if f["name"] == req.food_name), None)
    ratio = req.grams / 100.0
    if matched:
        kcal = round(matched["kcal_per_100g"] * ratio, 1)
        protein = round(matched["protein"] * ratio, 1)
        carbs = round(matched["carbs"] * ratio, 1)
        fat = round(matched["fat"] * ratio, 1)
    else:
        kcal = round(140.0 * ratio, 1)
        protein = round(8.0 * ratio, 1)
        carbs = round(18.0 * ratio, 1)
        fat = round(4.0 * ratio, 1)

    rec_date = req.record_date or date.today()
    row = DietRecord(
        user_id=user.id,
        record_date=rec_date,
        meal_type=req.meal_type,
        food_name=req.food_name,
        grams=req.grams,
        calories=kcal,
        protein_g=protein,
        carbs_g=carbs,
        fat_g=fat,
    )
    db.add(row)

    # 同步累加至当日热量摄入
    daily = (
        db.query(HealthDailyMetric)
        .filter(
            HealthDailyMetric.user_id == user.id,
            HealthDailyMetric.metric_date == rec_date,
        )
        .first()
    )
    if daily:
        daily.calories_in = round((daily.calories_in or 0.0) + kcal, 1)

    db.commit()
    db.refresh(row)
    return {
        "id": row.id,
        "food_name": row.food_name,
        "calories": row.calories,
        "protein_g": row.protein_g,
        "carbs_g": row.carbs_g,
        "fat_g": row.fat_g,
    }


@router.delete("/diet/{diet_id}")
def delete_diet_record(
    diet_id: int,
    user: SysUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = (
        db.query(DietRecord)
        .filter(DietRecord.id == diet_id, DietRecord.user_id == user.id)
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="饮食记录不存在")
    # 同步扣减当日热量摄入
    daily = (
        db.query(HealthDailyMetric)
        .filter(
            HealthDailyMetric.user_id == user.id,
            HealthDailyMetric.metric_date == row.record_date,
        )
        .first()
    )
    if daily:
        daily.calories_in = round(max(0.0, (daily.calories_in or 0.0) - (row.calories or 0.0)), 1)
    db.delete(row)
    db.commit()
    return {"ok": True}
