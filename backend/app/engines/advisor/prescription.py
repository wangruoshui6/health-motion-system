from typing import Any, Dict, List


def build_weekly_prescription(
    body_metrics: Dict[str, Any],
    recent_daily: List[Dict[str, Any]],
    latest_load: Dict[str, Any] | None,
    pose_sessions: List[Dict[str, Any]],
    unresolved_alerts: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    完全基于确定性量化指标与本地运动安全规则库生成结构化个人健康周报（零黑盒幻觉）。
    """
    avg_steps = (
        int(round(sum(d["steps"] for d in recent_daily) / len(recent_daily)))
        if recent_daily
        else 0
    )
    avg_sleep = (
        round(sum(d["sleep_hours"] for d in recent_daily) / len(recent_daily), 1)
        if recent_daily
        else 0.0
    )
    avg_rhr = (
        int(round(sum(d["avg_resting_hr"] for d in recent_daily) / len(recent_daily)))
        if recent_daily
        else 60
    )
    avg_cal_in = (
        int(round(sum(d["calories_in"] for d in recent_daily) / len(recent_daily)))
        if recent_daily
        else 0
    )
    avg_cal_out = (
        int(round(sum(d["calories_out"] for d in recent_daily) / len(recent_daily)))
        if recent_daily
        else 0
    )

    tsb = latest_load["tsb_balance"] if latest_load else 0.0
    fatigue_status = latest_load["fatigue_status"] if latest_load else "数据积累中"

    # 汇总视觉姿态短板
    error_counter: Dict[str, int] = {}
    for s in pose_sessions:
        for err in s.get("errors", []):
            name = err["error_name"]
            error_counter[name] = error_counter.get(name, 0) + 1
    top_errors = sorted(error_counter.items(), key=lambda x: x[1], reverse=True)[:3]

    # 生成规则驱动的可执行建议
    recommendations: List[Dict[str, str]] = []

    if any(a["risk_level"] == "HIGH" for a in unresolved_alerts) or tsb < -15.0:
        recommendations.append(
            {
                "category": "安全与恢复（高优先级）",
                "rule_source": "Banister TSB 负荷阈值 + 孤立森林高危预警规则",
                "content": f"当前体能状态平衡值 TSB={tsb}（{fatigue_status}），且存在未处理的高危生理异常。未来 3 天请执行减量周期（Deload），暂停极限重量深蹲/无氧冲刺，以 Z1/Z2 轻松有氧与泡沫轴放松为主。",
            }
        )
    else:
        recommendations.append(
            {
                "category": "训练负荷编排",
                "rule_source": "ACSM 每周 150 分钟中等强度有氧 + 2 次抗阻指南",
                "content": f"当前体能状态 TSB={tsb}（{fatigue_status}），恢复良好。建议下周安排 3 次 Z2-Z3 有氧跑（每次 30~40 分钟）+ 2 次基础抗阻力量训练。",
            }
        )

    if top_errors:
        err_text = "、".join(f"{name}({cnt}次)" for name, cnt in top_errors)
        recommendations.append(
            {
                "category": "视觉动作技术专项纠正",
                "rule_source": "计算机视觉骨骼姿态诊断历史聚合",
                "content": f"近期视频分析高频暴露的薄弱环节为：{err_text}。建议每次正式训练前增加 5 分钟徒手慢速控制组，重点强化髋踝灵活性与核心抗伸展稳定性，并录制侧面视频复检。",
            }
        )
    else:
        recommendations.append(
            {
                "category": "运动动作质量维护",
                "rule_source": "视觉姿态分析闭环规则",
                "content": "近期已记录动作规范度表现良好，建议定期上传深蹲/俯卧撑/哑铃弯举侧面视频，持续监测力竭后期的动作变形风险。",
            }
        )

    target_kcal = body_metrics["target_kcal"]
    if avg_cal_in > 0 and avg_cal_in > target_kcal + 250:
        diet_tip = f"近 7 日平均摄入 {avg_cal_in} kcal，高于目标值 {target_kcal} kcal。建议减少精制碳水与隐形油脂，将蛋白质比例提升至总热量 25%~30%。"
    elif avg_cal_in > 0 and avg_cal_in < body_metrics["bmr"] - 100:
        diet_tip = f"近 7 日平均摄入 {avg_cal_in} kcal，低于基础代谢 {body_metrics['bmr']} kcal，易导致肌肉流失与代谢下降，建议适当补充优质碳水与蛋白。"
    else:
        diet_tip = f"当前 BMI={body_metrics['bmi']}（{body_metrics['bmi_label']}），每日建议目标摄入约 {target_kcal} kcal，运动后 1 小时内注意补充 20~30g 优质蛋白。"
    recommendations.append(
        {
            "category": "膳食热量与代谢管理",
            "rule_source": "《中国居民膳食指南》与 Mifflin-St Jeor 能量平衡模型",
            "content": diet_tip,
        }
    )

    if avg_sleep < 7.0 and avg_sleep > 0:
        recommendations.append(
            {
                "category": "睡眠与神经恢复",
                "rule_source": "睡眠恢复基线规则（成人建议 7~9 小时）",
                "content": f"近 7 日平均睡眠仅 {avg_sleep} 小时，建议将入睡时间提前 30~45 分钟，睡前 2 小时避免剧烈运动与咖啡因摄入。",
            }
        )

    # 下周 7 天结构化计划表
    is_recovery_week = tsb < -12.0 or any(a["risk_level"] == "HIGH" for a in unresolved_alerts)
    weekly_plan = [
        {"day": "周一", "focus": "核心激活 + 低强度拉伸" if is_recovery_week else "下肢力量（深蹲 4×12 姿态自检）", "intensity": "低 (Z1)" if is_recovery_week else "中高"},
        {"day": "周二", "focus": "轻松慢跑 3km (Z2)" if is_recovery_week else "有氧慢跑 5km（维持 Z2-Z3 心率）", "intensity": "中低"},
        {"day": "周三", "focus": "完全休息 + 睡眠修复", "intensity": "恢复日"},
        {"day": "周四", "focus": "徒手关节灵活性训练" if is_recovery_week else "上肢抗阻（俯卧撑 + 哑铃弯举 4×12）", "intensity": "低" if is_recovery_week else "中高"},
        {"day": "周五", "focus": "快走 30 分钟", "intensity": "低 (Z1-Z2)"},
        {"day": "周六", "focus": "户外有氧慢跑 4~6km（导出 GPX 复盘）", "intensity": "中"},
        {"day": "周日", "focus": "拉伸放松 + 上传运动视频复检 DTW 评分", "intensity": "恢复复盘"},
    ]

    return {
        "kpis": {
            "avg_steps": avg_steps,
            "avg_sleep_hours": avg_sleep,
            "avg_resting_hr": avg_rhr,
            "avg_calories_in": avg_cal_in,
            "avg_calories_out": avg_cal_out,
            "tsb_balance": tsb,
            "fatigue_status": fatigue_status,
            "unresolved_alert_count": len(unresolved_alerts),
        },
        "top_pose_errors": [{"name": k, "count": v} for k, v in top_errors],
        "recommendations": recommendations,
        "weekly_plan": weekly_plan,
        "engine_note": "本报告由本地确定性运动生理模型与规则库生成，所有指标均可溯源，无黑盒大模型幻觉风险。",
    }
