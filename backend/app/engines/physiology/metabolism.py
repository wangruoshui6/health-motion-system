from typing import Dict, Any

ACTIVITY_FACTORS = {
    "sedentary": 1.2,
    "light": 1.375,
    "moderate": 1.55,
    "active": 1.725,
}


def compute_body_metrics(
    gender: str,
    age: int,
    height_cm: float,
    weight_kg: float,
    activity_level: str = "moderate",
    target_goal: str = "fat_loss",
) -> Dict[str, Any]:
    """
    计算个人基础健康指标：
    - BMI 与体态分级（中国成人标准）
    - Mifflin-St Jeor 基础代谢率 (BMR)
    - 每日总能量消耗 (TDEE) 与目标热量建议
    """
    height_m = max(height_cm / 100.0, 0.5)
    bmi = round(weight_kg / (height_m * height_m), 1)
    if bmi < 18.5:
        bmi_label = "偏瘦"
    elif bmi < 24.0:
        bmi_label = "标准健康"
    elif bmi < 28.0:
        bmi_label = "超重"
    else:
        bmi_label = "肥胖"

    if gender == "female":
        bmr = 10.0 * weight_kg + 6.25 * height_cm - 5.0 * age - 161.0
    else:
        bmr = 10.0 * weight_kg + 6.25 * height_cm - 5.0 * age + 5.0
    bmr = round(bmr, 0)

    factor = ACTIVITY_FACTORS.get(activity_level, 1.55)
    tdee = round(bmr * factor, 0)

    if target_goal == "fat_loss":
        target_kcal = max(bmr, tdee - 350)
        goal_label = "科学减脂（温和热量缺口 -350 kcal）"
    elif target_goal == "muscle_gain":
        target_kcal = tdee + 280
        goal_label = "增肌塑形（可控热量盈余 +280 kcal）"
    else:
        target_kcal = tdee
        goal_label = "维持体能与健康体重"

    return {
        "bmi": bmi,
        "bmi_label": bmi_label,
        "bmr": int(bmr),
        "tdee": int(tdee),
        "target_kcal": int(target_kcal),
        "goal_label": goal_label,
    }
