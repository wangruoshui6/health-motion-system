"""
基于 OpenCV Lab 色彩显著性 + 中心先验掩码的餐盘食物前景分割与分量估算模块。
用于在拍照识别食物类别后，自动估计画面中食物占比并给出建议克重及可视化分割标注图。
"""
from pathlib import Path
from typing import Dict, Any
import cv2
import numpy as np


def estimate_food_portion_and_overlay(
    image_bgr: np.ndarray,
    default_serving_g: float,
    output_path: Path,
    food_name: str,
    confidence_pct: float,
) -> Dict[str, Any]:
    h, w = image_bgr.shape[:2]
    max_side = 640
    if max(h, w) > max_side:
        scale = max_side / max(h, w)
        img = cv2.resize(image_bgr, (int(w * scale), int(h * scale)))
    else:
        img = image_bgr.copy()
    ih, iw = img.shape[:2]

    # 1. Lab 空间计算相对于图像四周背景边缘的颜色显著度（Saliency）
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB).astype(np.float32)
    border_pixels = np.concatenate(
        [
            lab[: max(4, ih // 12), :].reshape(-1, 3),
            lab[-max(4, ih // 12) :, :].reshape(-1, 3),
            lab[:, : max(4, iw // 12)].reshape(-1, 3),
            lab[:, -max(4, iw // 12) :].reshape(-1, 3),
        ],
        axis=0,
    )
    bg_median = np.median(border_pixels, axis=0)
    dist_map = np.linalg.norm(lab - bg_median, axis=2)

    # 归一化显著度 + 轻微中心先验高斯权重（餐盘/食物通常位于画面中央）
    norm_dist = dist_map / max(float(np.percentile(dist_map, 97)), 1e-4)
    yy, xx = np.mgrid[0:ih, 0:iw]
    cy, cx = ih / 2.0, iw / 2.0
    center_prior = np.exp(-(((xx - cx) / (iw * 0.44)) ** 2 + ((yy - cy) / (ih * 0.44)) ** 2))
    saliency = np.clip(norm_dist * 0.72 + center_prior * 0.35, 0.0, 1.5)

    thresh = max(0.45, float(np.percentile(saliency, 55)) * 0.92)
    mask = (saliency > thresh).astype(np.uint8) * 255

    # 形态学去噪平滑
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)

    fg_ratio = float(np.count_nonzero(mask)) / float(ih * iw)
    fg_ratio = float(np.clip(fg_ratio, 0.12, 0.85))
    fg_pct = round(fg_ratio * 100.0, 1)

    # 根据餐盘占比映射到 0.70x ~ 1.40x 标准份量系数
    scale_factor = float(np.clip(0.65 + (fg_ratio - 0.18) * 1.45, 0.65, 1.45))
    suggested_g = int(round((default_serving_g * scale_factor) / 5.0) * 5)
    suggested_g = max(20, suggested_g)

    # 2. 绘制食物分割半透明高亮与轮廓框
    overlay = img.copy()
    tinted = np.zeros_like(img)
    tinted[mask > 0] = (180, 215, 25)  # 青绿色食物区域着色
    cv2.addWeighted(tinted, 0.22, overlay, 1.0, 0, overlay)

    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if contours:
        largest = max(contours, key=cv2.contourArea)
        cv2.drawContours(overlay, [largest], -1, (16, 185, 129), 2, cv2.LINE_AA)
        x, y, bw, bh = cv2.boundingRect(largest)
        cv2.rectangle(overlay, (x, y), (x + bw, y + bh), (56, 189, 248), 2, cv2.LINE_AA)

    # 顶部紧凑状态条（纯英文/数字避免缺字体问题，也可搭配前端中文徽章）
    cv2.rectangle(overlay, (10, 10), (min(iw - 10, 310), 42), (15, 23, 42), -1)
    cv2.putText(
        overlay,
        f"Food ROI: {fg_pct}% | Est: {suggested_g}g | Conf: {confidence_pct:.1f}%",
        (18, 31),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.52,
        (110, 231, 183),
        1,
        cv2.LINE_AA,
    )

    cv2.imwrite(str(output_path), overlay)
    return {
        "area_ratio_pct": fg_pct,
        "portion_scale": round(scale_factor, 2),
        "suggested_grams": suggested_g,
        "portion_label": "大份" if scale_factor >= 1.18 else ("小份" if scale_factor <= 0.85 else "标准份"),
    }
