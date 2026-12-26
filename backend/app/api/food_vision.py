import io
from pathlib import Path
import uuid
import cv2
import numpy as np
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from PIL import Image

from app.engines.food.portion_estimator import estimate_food_portion_and_overlay
from app.engines.food.recognizer import (
    FOOD_SCAN_DIR,
    ONNX_PATH,
    get_food_recognizer,
    load_food_database,
)
from app.core.security import get_current_user
from app.models.user import SysUser

router = APIRouter(prefix="/api/food", tags=["本地多模态拍照食物热量识别"])


@router.get("/engine-status")
def get_food_engine_status():
    rec = get_food_recognizer()
    return {
        "ready": rec.is_ready,
        "model_downloaded": ONNX_PATH.exists(),
        "backend": rec.backend_name,
        "catalog_size": len(load_food_database()),
    }


@router.post("/recognize")
async def recognize_food_image(
    file: UploadFile = File(...),
    user: SysUser = Depends(get_current_user),  # noqa: ARG001
):
    """
    接收上传或手机拍摄的食物图片，在本地执行：
    1. Chinese-CLIP (ONNX INT8) 跨模态检索 76 种中餐/健身菜品 Top-5 概率
    2. OpenCV Lab 显著性前景分割 + 餐盘占比克重估算 + 标注预览图生成
    全链路零外部大模型 API 调用。
    """
    content = await file.read()
    if len(content) == 0:
        raise HTTPException(status_code=400, detail="上传图片为空")
    try:
        pil_img = Image.open(io.BytesIO(content)).convert("RGB")
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"无法解析图片文件：{exc}") from exc

    recognizer = get_food_recognizer()
    try:
        res = await run_in_threadpool(recognizer.recognize_pil, pil_img, 5)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"食物视觉识别失败：{exc}") from exc

    # 执行 OpenCV 食物区域分割与建议份量估算
    uid = uuid.uuid4().hex[:10]
    raw_name = f"food_raw_{uid}.jpg"
    overlay_name = f"food_roi_{uid}.jpg"
    pil_img.save(FOOD_SCAN_DIR / raw_name, format="JPEG", quality=88)

    bgr = cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGB2BGR)
    top1 = res["candidates"][0]
    portion = await run_in_threadpool(
        estimate_food_portion_and_overlay,
        bgr,
        float(top1["default_serving_g"]),
        FOOD_SCAN_DIR / overlay_name,
        top1["name"],
        float(top1["confidence_pct"]),
    )

    suggested_g = portion["suggested_grams"]
    ratio = suggested_g / 100.0
    estimated_nutrition = {
        "grams": suggested_g,
        "calories": round(top1["kcal_per_100g"] * ratio, 1),
        "protein_g": round(top1["protein"] * ratio, 1),
        "carbs_g": round(top1["carbs"] * ratio, 1),
        "fat_g": round(top1["fat"] * ratio, 1),
    }

    return {
        "backend": res["backend"],
        "latency_ms": res["latency_ms"],
        "catalog_size": res["catalog_size"],
        "raw_image_url": f"/media/food_scans/{raw_name}",
        "overlay_image_url": f"/media/food_scans/{overlay_name}",
        "top1": top1,
        "candidates": res["candidates"],
        "portion": portion,
        "estimated_nutrition": estimated_nutrition,
    }
