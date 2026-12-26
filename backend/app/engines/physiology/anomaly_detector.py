from typing import Any, Dict, List
import numpy as np
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler


def detect_health_anomalies(records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    结合【孤立森林 IsolationForest（多维联合离群检测）】与【EWMA 个人动态基线归因】，
    自动识别静息心率骤升、睡眠断崖下滑、高负荷叠加等潜在健康风险。
    """
    if len(records) < 7:
        return []

    # 构造 4 维特征矩阵: [静息心率, 睡眠时长, 当日训练冲量TRIMP, 日步数]
    features = np.array(
        [
            [
                float(r["avg_resting_hr"]),
                float(r["sleep_hours"]),
                float(r.get("daily_trimp", 0.0)),
                float(r["steps"]),
            ]
            for r in records
        ],
        dtype=float,
    )

    scaler = StandardScaler()
    x_scaled = scaler.fit_transform(features)

    model = IsolationForest(
        n_estimators=120,
        contamination=min(0.18, max(0.08, 2.0 / len(records))),
        random_state=42,
    )
    preds = model.fit_predict(x_scaled)  # -1 表示异常
    # decision_function 越小越异常，转为 0~100 风险分
    raw_scores = model.decision_function(x_scaled)

    # 计算 EWMA 个人动态基线（alpha=0.25）用于可解释归因
    alpha = 0.25
    ewma_hr = [float(records[0]["avg_resting_hr"])]
    ewma_sleep = [float(records[0]["sleep_hours"])]
    for i in range(1, len(records)):
        ewma_hr.append(alpha * float(records[i]["avg_resting_hr"]) + (1 - alpha) * ewma_hr[-1])
        ewma_sleep.append(alpha * float(records[i]["sleep_hours"]) + (1 - alpha) * ewma_sleep[-1])

    alerts: List[Dict[str, Any]] = []
    for i, rec in enumerate(records):
        base_hr = ewma_hr[max(0, i - 1)]
        base_sleep = ewma_sleep[max(0, i - 1)]
        hr_delta = float(rec["avg_resting_hr"]) - base_hr
        sleep_delta = float(rec["sleep_hours"]) - base_sleep
        trimp = float(rec.get("daily_trimp", 0.0))

        is_if_anomaly = preds[i] == -1
        is_ewma_alert = (hr_delta >= 7.0) or (sleep_delta <= -1.6) or (trimp >= 105.0 and hr_delta >= 4.0)

        if not (is_if_anomaly or is_ewma_alert):
            continue

        # 归一化风险分 (0~100)
        anomaly_score = round(float(np.clip((0.25 - raw_scores[i]) * 200.0, 45.0, 98.0)), 1)

        reasons = []
        alert_type = "MULTI_METRIC_ANOMALY"
        title = "多维生理指标联合异常预警"
        suggestion = "建议未来 24-48 小时降低中高强度训练负荷，优先保障 7.5 小时以上睡眠并补充水分电解质。"

        if hr_delta >= 6.5 and sleep_delta <= -1.3:
            alert_type = "OVERLOAD_FATIGUE"
            title = "过度疲劳与恢复不足高危预警"
            reasons.append(f"静息心率较个人基线飙升 +{hr_delta:.1f} bpm（实测 {rec['avg_resting_hr']} bpm）")
            reasons.append(f"睡眠时长骤降 {sleep_delta:.1f} 小时（仅 {rec['sleep_hours']} h）")
            if trimp >= 70:
                reasons.append(f"叠加高训练负荷 TRIMP={trimp:.0f}")
            suggestion = "身体出现典型交感神经疲劳信号，强烈建议明日安排完全休息或 Z1 低强度拉伸，暂停高强度无氧与间歇跑。"
        elif hr_delta >= 6.5:
            alert_type = "RESTING_HR_SPIKE"
            title = "静息心率显著偏离基线"
            reasons.append(f"静息心率较个人 EWMA 基线({base_hr:.1f} bpm) 升高 +{hr_delta:.1f} bpm")
            suggestion = "请排查近期是否存在熬夜、感染前兆、心理压力或训练过量，建议以低强度有氧过渡。"
        elif sleep_delta <= -1.5:
            alert_type = "SLEEP_DEFICIT"
            title = "睡眠时长断崖式下滑"
            reasons.append(f"睡眠仅 {rec['sleep_hours']} h，低于个人动态基线 {base_sleep:.1f} h")
            suggestion = "睡眠不足会显著降低神经肌肉控制力并增加运动受伤概率，次日力量训练建议减重 20%。"
        elif trimp >= 100:
            alert_type = "TRAINING_SPIKE"
            title = "单日训练冲量异常激增"
            reasons.append(f"当日 TRIMP 达 {trimp:.1f}，显著高于日常体能储备水平")
            suggestion = "注意肌肉微损伤修复，补充优质蛋白（1.6g/kg）并安排 48 小时恢复窗口。"
        else:
            reasons.append(
                f"孤立森林检测到当日生理特征组合（HR={rec['avg_resting_hr']}, 睡眠={rec['sleep_hours']}h, 步数={rec['steps']}）显著偏离个人常态分布"
            )

        risk_level = "HIGH" if (anomaly_score >= 78.0 or alert_type == "OVERLOAD_FATIGUE") else "MEDIUM"
        alerts.append(
            {
                "metric_date": rec["metric_date"],
                "alert_type": alert_type,
                "algorithm": "IsolationForest + EWMA",
                "anomaly_score": anomaly_score,
                "risk_level": risk_level,
                "title": title,
                "description": "；".join(reasons) + "。",
                "suggestion": suggestion,
            }
        )

    return alerts
