from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import (
    create_access_token,
    get_current_user,
    hash_password,
    verify_password,
)
from app.engines.physiology.metabolism import compute_body_metrics
from app.models.user import SysUser

router = APIRouter(prefix="/api/auth", tags=["用户与生理基线"])


class LoginRequest(BaseModel):
    username: str
    password: str


class RegisterRequest(BaseModel):
    username: str
    password: str
    nickname: str = "新用户"


class ProfileUpdateRequest(BaseModel):
    nickname: str | None = None
    gender: str | None = None
    age: int | None = None
    height_cm: float | None = None
    weight_kg: float | None = None
    resting_hr: int | None = None
    max_hr: int | None = None
    activity_level: str | None = None
    target_goal: str | None = None


def _serialize_user(user: SysUser):
    metrics = compute_body_metrics(
        gender=user.gender,
        age=user.age,
        height_cm=user.height_cm,
        weight_kg=user.weight_kg,
        activity_level=user.activity_level,
        target_goal=user.target_goal,
    )
    return {
        "id": user.id,
        "username": user.username,
        "nickname": user.nickname,
        "gender": user.gender,
        "age": user.age,
        "height_cm": user.height_cm,
        "weight_kg": user.weight_kg,
        "resting_hr": user.resting_hr,
        "max_hr": user.max_hr,
        "activity_level": user.activity_level,
        "target_goal": user.target_goal,
        "body_metrics": metrics,
    }


@router.post("/login")
def login(req: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(SysUser).filter(SysUser.username == req.username).first()
    if not user or not verify_password(req.password, user.password_hash):
        raise HTTPException(status_code=400, detail="用户名或密码错误（演示账号：demo / demo123）")
    token = create_access_token(user.id, user.username)
    return {"access_token": token, "token_type": "bearer", "user": _serialize_user(user)}


@router.post("/register")
def register(req: RegisterRequest, db: Session = Depends(get_db)):
    exists = db.query(SysUser).filter(SysUser.username == req.username).first()
    if exists:
        raise HTTPException(status_code=400, detail="用户名已存在")
    user = SysUser(
        username=req.username,
        nickname=req.nickname,
        password_hash=hash_password(req.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    token = create_access_token(user.id, user.username)
    return {"access_token": token, "token_type": "bearer", "user": _serialize_user(user)}


@router.get("/profile")
def get_profile(user: SysUser = Depends(get_current_user)):
    return _serialize_user(user)


@router.put("/profile")
def update_profile(
    req: ProfileUpdateRequest,
    user: SysUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    for field, val in req.model_dump(exclude_none=True).items():
        setattr(user, field, val)
    if req.age is not None and req.max_hr is None:
        user.max_hr = max(150, 220 - req.age)
    db.commit()
    db.refresh(user)
    return _serialize_user(user)
