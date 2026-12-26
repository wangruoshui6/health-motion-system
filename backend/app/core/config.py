from pathlib import Path
import os

BASE_DIR = Path(__file__).resolve().parents[2]
STORAGE_DIR = BASE_DIR / "storage"
UPLOAD_DIR = STORAGE_DIR / "uploads"
PROCESSED_DIR = STORAGE_DIR / "processed"
SNAPSHOT_DIR = STORAGE_DIR / "snapshots"
DATA_DIR = BASE_DIR / "app" / "data"

for _d in (STORAGE_DIR, UPLOAD_DIR, PROCESSED_DIR, SNAPSHOT_DIR, DATA_DIR):
    _d.mkdir(parents=True, exist_ok=True)

# 默认使用 SQLite 实现零配置本地即刻运行；如需切换 MySQL 8.0，仅需设置环境变量：
# DATABASE_URL=mysql+pymysql://root:password@127.0.0.1:3306/health_motion?charset=utf8mb4
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    f"sqlite:///{(STORAGE_DIR / 'health_motion.db').as_posix()}",
)

JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "health-motion-thesis-secret-2026")
JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_HOURS = 72
