from datetime import datetime
from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship
from app.core.database import Base


class WorkoutTrackSession(Base):
    __tablename__ = "workout_track_session"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("sys_user.id"), nullable=False, index=True)
    title = Column(String(128), default="户外跑步训练")
    sport_type = Column(String(32), default="running")
    source_file = Column(String(255), default="")
    distance_km = Column(Float, default=0.0)
    duration_sec = Column(Integer, default=0)
    avg_pace_min_km = Column(Float, default=0.0)
    avg_hr = Column(Integer, default=0)
    max_hr = Column(Integer, default=0)
    elevation_gain_m = Column(Float, default=0.0)
    trimp_score = Column(Float, default=0.0)
    calories_burned = Column(Float, default=0.0)
    raw_point_count = Column(Integer, default=0)
    simplified_point_count = Column(Integer, default=0)
    hr_zones_json = Column(Text, default="{}")
    start_time = Column(DateTime, default=datetime.utcnow)
    created_at = Column(DateTime, default=datetime.utcnow)

    points = relationship(
        "WorkoutTrackPoint", back_populates="track", cascade="all, delete-orphan"
    )


class WorkoutTrackPoint(Base):
    __tablename__ = "workout_track_point"

    id = Column(Integer, primary_key=True, index=True)
    track_id = Column(
        Integer, ForeignKey("workout_track_session.id"), nullable=False, index=True
    )
    seq_index = Column(Integer, default=0)
    lat = Column(Float, nullable=False)
    lng = Column(Float, nullable=False)
    elevation = Column(Float, default=0.0)
    heart_rate = Column(Integer, default=0)
    pace_min_km = Column(Float, default=0.0)
    distance_acc_km = Column(Float, default=0.0)
    elapsed_sec = Column(Integer, default=0)

    track = relationship("WorkoutTrackSession", back_populates="points")
