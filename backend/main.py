from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api import alerts, auth, dashboard, food_vision, health_data, pose_analysis, workout_track
from app.core.config import STORAGE_DIR
from app.core.database import Base, SessionLocal, engine
from app.core.seed import ensure_seed_data
from app.engines.food.recognizer import warmup_food_recognizer_async
from app.engines.pose.detector import warmup_pose_detector_async
import app.models  # noqa: F401 确保所有 ORM 表注册到 Base.metadata


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        ensure_seed_data(db)
    finally:
        db.close()
    warmup_pose_detector_async()
    warmup_food_recognizer_async()
    yield


app = FastAPI(
    title="个人健康管理与运动分析系统 API",
    description="无外设多源数据接入 + 视觉运动姿态分析引擎 + 生理负荷与异常预警引擎",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 挂载视频、错帧截图与上传文件静态访问路径
app.mount("/media", StaticFiles(directory=str(STORAGE_DIR)), name="media")

app.include_router(auth.router)
app.include_router(dashboard.router)
app.include_router(pose_analysis.router)
app.include_router(food_vision.router)
app.include_router(workout_track.router)
app.include_router(health_data.router)
app.include_router(alerts.router)


@app.get("/api/health-check")
def health_check():
    return {"status": "ok", "system": "个人健康管理与运动分析系统"}
