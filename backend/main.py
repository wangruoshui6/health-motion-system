from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse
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

app.add_middleware(GZipMiddleware, minimum_size=1000)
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


# 单端口生产/公网穿透模式：自动托管 frontend/dist 静态资源与 SPA 路由回退
FRONTEND_DIST = Path(__file__).resolve().parents[1] / "frontend" / "dist"
if (FRONTEND_DIST / "assets").is_dir():
    app.mount(
        "/assets",
        StaticFiles(directory=str(FRONTEND_DIST / "assets")),
        name="frontend-assets",
    )


@app.get("/{full_path:path}")
def serve_vue_spa(full_path: str):
    if full_path.startswith("api/") or full_path.startswith("media/"):
        raise HTTPException(status_code=404, detail="Not Found")
    if not (FRONTEND_DIST / "index.html").is_file():
        return {"message": "后端运行正常，请先构建前端或访问 http://127.0.0.1:5173"}
    if full_path:
        candidate = (FRONTEND_DIST / full_path).resolve()
        if candidate.is_file() and FRONTEND_DIST.resolve() in candidate.parents:
            return FileResponse(str(candidate))
    return FileResponse(str(FRONTEND_DIST / "index.html"))
