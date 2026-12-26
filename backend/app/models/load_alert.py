from datetime import date, datetime
from sqlalchemy import Boolean, Column, Date, DateTime, Float, ForeignKey, Integer, String, Text
from app.core.database import Base


class TrainingLoadDaily(Base):
    __tablename__ = "training_load_daily"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("sys_user.id"), nullable=False, index=True)
    load_date = Column(Date, nullable=False, index=True)
    daily_trimp = Column(Float, default=0.0)
    atl_7d = Column(Float, default=0.0)
    ctl_42d = Column(Float, default=0.0)
    tsb_balance = Column(Float, default=0.0)
    fatigue_status = Column(String(64), default="适宜积累")


class HealthAlertLog(Base):
    __tablename__ = "health_alert_log"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("sys_user.id"), nullable=False, index=True)
    metric_date = Column(Date, default=date.today)
    alert_type = Column(String(64), nullable=False)
    algorithm = Column(String(64), default="IsolationForest + EWMA")
    anomaly_score = Column(Float, default=0.0)
    risk_level = Column(String(16), default="MEDIUM")  # LOW / MEDIUM / HIGH
    title = Column(String(128), nullable=False)
    description = Column(Text, default="")
    suggestion = Column(Text, default="")
    is_resolved = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)
