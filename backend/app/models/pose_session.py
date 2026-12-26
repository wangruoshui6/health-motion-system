from datetime import datetime
from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship
from app.core.database import Base


class PoseAnalysisSession(Base):
    __tablename__ = "pose_analysis_session"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("sys_user.id"), nullable=False, index=True)
    exercise_type = Column(String(32), nullable=False)  # squat / pushup / curl
    source_mode = Column(String(32), default="upload")  # upload / demo_sim / webcam
    raw_video_url = Column(String(255), default="")
    rendered_video_url = Column(String(255), default="")
    duration_sec = Column(Float, default=0.0)
    fps = Column(Float, default=25.0)
    total_reps = Column(Integer, default=0)
    valid_reps = Column(Integer, default=0)
    invalid_reps = Column(Integer, default=0)
    dtw_score = Column(Float, default=0.0)
    jitter_reduction_pct = Column(Float, default=0.0)
    calories_burned = Column(Float, default=0.0)
    detector_backend = Column(String(64), default="mediapipe_pose")
    angle_series_json = Column(Text, default="[]")
    rep_scores_json = Column(Text, default="[]")
    summary_text = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.utcnow)

    errors = relationship(
        "PoseErrorDetail", back_populates="session", cascade="all, delete-orphan"
    )


class PoseErrorDetail(Base):
    __tablename__ = "pose_error_detail"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(
        Integer, ForeignKey("pose_analysis_session.id"), nullable=False, index=True
    )
    rep_index = Column(Integer, default=1)
    timestamp_sec = Column(Float, default=0.0)
    error_code = Column(String(64), nullable=False)
    error_name = Column(String(128), nullable=False)
    measured_value = Column(Float, default=0.0)
    threshold_value = Column(Float, default=0.0)
    unit = Column(String(16), default="°")
    severity = Column(String(16), default="medium")  # medium / high
    snapshot_url = Column(String(255), default="")
    suggestion = Column(Text, default="")

    session = relationship("PoseAnalysisSession", back_populates="errors")
