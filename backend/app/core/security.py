from datetime import datetime, timedelta, timezone
import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import ACCESS_TOKEN_EXPIRE_HOURS, JWT_ALGORITHM, JWT_SECRET_KEY
from app.core.database import get_db
from app.models.user import SysUser

bearer_scheme = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except Exception:
        return False


def create_access_token(user_id: int, username: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(hours=ACCESS_TOKEN_EXPIRE_HOURS)
    payload = {"sub": str(user_id), "username": username, "exp": expire}
    return jwt.encode(payload, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> SysUser:
    # 若前端携带 Token 则严格校验；同时兼容演示模式自动回退到默认演示账号
    if credentials is not None:
        try:
            payload = jwt.decode(
                credentials.credentials, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM]
            )
            user_id = int(payload.get("sub", 0))
            user = db.query(SysUser).filter(SysUser.id == user_id).first()
            if user:
                return user
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="登录态无效或已过期，请重新登录",
            ) from exc

    demo_user = db.query(SysUser).filter(SysUser.username == "demo").first()
    if demo_user:
        return demo_user
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED, detail="请先登录系统"
    )
