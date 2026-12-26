from datetime import datetime
from sqlalchemy import Column, DateTime, Float, Integer, String
from app.core.database import Base


class SysUser(Base):
    __tablename__ = "sys_user"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(64), unique=True, nullable=False, index=True)
    nickname = Column(String(64), default="演示用户")
    password_hash = Column(String(255), nullable=False)
    gender = Column(String(16), default="male")  # male / female
    age = Column(Integer, default=22)
    height_cm = Column(Float, default=175.0)
    weight_kg = Column(Float, default=68.5)
    resting_hr = Column(Integer, default=60)
    max_hr = Column(Integer, default=198)
    activity_level = Column(String(32), default="moderate")  # sedentary/light/moderate/active
    target_goal = Column(String(32), default="fat_loss")  # fat_loss/maintain/muscle_gain
    created_at = Column(DateTime, default=datetime.utcnow)
