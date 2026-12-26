import math
from typing import Any, Dict, List


def calc_karvonen_zones(
    hr_series: List[int], resting_hr: int, max_hr: int
) -> Dict[str, Any]:
    """
    基于 Karvonen 储备心率法 (HRR) 划分 5 大运动心率训练区间，
    统计各区间占比，用于科学评估有氧/燃脂/无氧训练分布。
    """
    hrr = max(max_hr - resting_hr, 40)
    zone_defs = [
        ("Z1", "热身恢复区 (50-60%)", 0.0, 0.60, "#94a3b8"),
        ("Z2", "基础燃脂区 (60-70%)", 0.60, 0.70, "#38bdf8"),
        ("Z3", "有氧耐力区 (70-80%)", 0.70, 0.80, "#34d399"),
        ("Z4", "乳酸阈值区 (80-90%)", 0.80, 0.90, "#f59e0b"),
        ("Z5", "极限无氧区 (90-100%)", 0.90, 2.00, "#ef4444"),
    ]
    counts = {z[0]: 0 for z in zone_defs}
    total = max(len(hr_series), 1)

    for hr in hr_series:
        pct = (hr - resting_hr) / hrr
        for code, _, lo, hi, _ in zone_defs:
            if lo <= pct < hi:
                counts[code] += 1
                break
        else:
            counts["Z1"] += 1

    zones = []
    for code, label, lo, hi, color in zone_defs:
        low_bpm = int(round(resting_hr + max(lo, 0.50) * hrr)) if code != "Z1" else resting_hr
        high_bpm = int(round(resting_hr + min(hi, 1.00) * hrr))
        pct_time = round(counts[code] / total * 100.0, 1)
        zones.append(
            {
                "code": code,
                "label": label,
                "range_bpm": f"{low_bpm}-{high_bpm} bpm",
                "percent": pct_time,
                "color": color,
            }
        )
    return {"zones": zones, "resting_hr": resting_hr, "max_hr": max_hr}


def calc_banister_trimp(
    duration_sec: int, avg_hr: int, resting_hr: int, max_hr: int, gender: str = "male"
) -> float:
    """
    Banister 指数训练冲量模型 (TRIMP):
    TRIMP = T(min) * HRR_ratio * 0.64 * exp(k * HRR_ratio)
    男 k=1.92, 女 k=1.67
    """
    duration_min = duration_sec / 60.0
    hrr_ratio = max(0.05, min(1.05, (avg_hr - resting_hr) / max(max_hr - resting_hr, 40)))
    k = 1.92 if gender == "male" else 1.67
    factor = 0.64 if gender == "male" else 0.86
    trimp = duration_min * hrr_ratio * factor * math.exp(k * hrr_ratio)
    return round(trimp, 1)


def classify_tsb_status(tsb: float) -> str:
    if tsb >= 12.0:
        return "充分恢复（可提强度）"
    if tsb >= 2.0:
        return "最佳竞技状态"
    if tsb >= -10.0:
        return "适宜体能积累"
    if tsb >= -20.0:
        return "疲劳累积（建议减量）"
    return "过度训练高危预警"


def calc_aerobic_decoupling(points: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    计算有氧解耦率 (Aerobic Decoupling, Pw:Hr) 与配速效率因子 (EF):
    EF = 速度(m/min) / 平均心率(bpm)
    对比前半程 EF1 与后半程 EF2，解耦率 = (EF1 - EF2) / EF1 * 100%。
    < 5% 表示有氧耐力基础扎实，> 10% 表示后半程心率漂移或配速衰退明显。
    """
    if len(points) < 6:
        return {"ef_overall": 0.0, "ef_first_half": 0.0, "ef_second_half": 0.0, "decoupling_pct": 0.0, "status": "样本不足"}

    def _seg_ef(seg):
        speeds = [1000.0 / max(float(p["pace_min_km"]), 2.5) for p in seg]
        hrs = [max(float(p["heart_rate"]), 60.0) for p in seg]
        avg_spd = sum(speeds) / len(speeds)
        avg_hr = sum(hrs) / len(hrs)
        return avg_spd / max(avg_hr, 1.0)

    mid = len(points) // 2
    ef1 = _seg_ef(points[:mid])
    ef2 = _seg_ef(points[mid:])
    ef_all = _seg_ef(points)
    dec = (ef1 - ef2) / max(ef1, 1e-6) * 100.0
    if dec < 5.0:
        status = "有氧耐力优异 (<5%)"
    elif dec < 10.0:
        status = "轻度心率漂移 (5-10%)"
    else:
        status = "显著有氧解耦 (>10%)"
    return {
        "ef_overall": round(ef_all, 3),
        "ef_first_half": round(ef1, 3),
        "ef_second_half": round(ef2, 3),
        "decoupling_pct": round(dec, 1),
        "status": status,
    }


def compute_atl_ctl_tsb_series(
    daily_trimp_records: List[Dict[str, Any]],
    init_atl: float = 32.0,
    init_ctl: float = 34.0,
) -> List[Dict[str, Any]]:
    """
    Banister 脉冲-响应负荷模型迭代计算：
    - ATL (7日急性疲劳负荷)
    - CTL (42日慢性体能储备)
    - TSB = CTL - ATL (体能状态平衡指标)
    """
    atl = init_atl
    ctl = init_ctl
    results = []
    for item in daily_trimp_records:
        trimp = float(item["daily_trimp"])
        atl = atl + (trimp - atl) / 7.0
        ctl = ctl + (trimp - ctl) / 42.0
        tsb = ctl - atl
        results.append(
            {
                "load_date": item["load_date"],
                "daily_trimp": round(trimp, 1),
                "atl_7d": round(atl, 1),
                "ctl_42d": round(ctl, 1),
                "tsb_balance": round(tsb, 1),
                "fatigue_status": classify_tsb_status(tsb),
            }
        )
    return results
