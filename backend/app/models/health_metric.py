from datetime import date, datetime
from sqlalchemy import Column, Date, DateTime, Float, ForeignKey, Integer, String
from app.core.database import Base


class HealthDailyMetric(Base):
    __tablename__ = "health_daily_metric"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("sys_user.id"), nullable=False, index=True)
    metric_date = Column(Date, nullable=False, index=True)
    steps = Column(Integer, default=0)
    sleep_hours = Column(Float, default=7.5)
    deep_sleep_hours = Column(Float, default=1.8)
    avg_resting_hr = Column(Integer, default=60)
    weight_kg = Column(Float, default=68.5)
    calories_in = Column(Float, default=0.0)
    calories_out = Column(Float, default=0.0)
    data_source = Column(String(64), default="fitbit_replay")  # manual / csv_import / fitbit_replay / pose_sync
    created_at = Column(DateTime, default=datetime.utcnow)


class DietRecord(Base):
    __tablename__ = "diet_record"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("sys_user.id"), nullable=False, index=True)
    record_date = Column(Date, default=date.today, index=True)
    meal_type = Column(String(32), default="lunch")  # breakfast / lunch / dinner / snack
    food_name = Column(String(128), nullable=False)
    grams = Column(Float, default=100.0)
    calories = Column(Float, default=0.0)
    protein_g = Column(Float, default=0.0)
    carbs_g = Column(Float, default=0.0)
    fat_g = Column(Float, default=0.0)
    created_at = Column(DateTime, default=datetime.utcnow)
