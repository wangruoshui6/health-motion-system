from datetime import datetime, timedelta
import math
from typing import Any, Dict, List, Tuple
import xml.etree.ElementTree as ET


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = (
        math.sin(dp / 2.0) ** 2
        + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    )
    return 2.0 * r * math.asin(min(1.0, math.sqrt(a)))


def _point_line_distance(pt: Tuple[float, float], start: Tuple[float, float], end: Tuple[float, float]) -> float:
    if start == end:
        return math.hypot(pt[0] - start[0], pt[1] - start[1])
    num = abs(
        (end[1] - start[1]) * pt[0]
        - (end[0] - start[0]) * pt[1]
        + end[0] * start[1]
        - end[1] * start[0]
    )
    den = math.hypot(end[1] - start[1], end[0] - start[0])
    return num / max(den, 1e-12)


def douglas_peucker(points: List[Dict[str, Any]], epsilon: float = 0.00008) -> List[Dict[str, Any]]:
    """
    道格拉斯-普克（Douglas-Peucker）GPS 轨迹抽稀算法：
    在保持路径几何形态误差不超过 epsilon（经纬度度数）的前提下，大幅压缩冗余轨迹点。
    """
    if len(points) <= 2:
        return points

    start = (points[0]["lat"], points[0]["lng"])
    end = (points[-1]["lat"], points[-1]["lng"])
    max_dist = -1.0
    max_idx = 0

    for i in range(1, len(points) - 1):
        d = _point_line_distance((points[i]["lat"], points[i]["lng"]), start, end)
        if d > max_dist:
            max_dist = d
            max_idx = i

    if max_dist > epsilon:
        left = douglas_peucker(points[: max_idx + 1], epsilon)
        right = douglas_peucker(points[max_idx:], epsilon)
        return left[:-1] + right
    return [points[0], points[-1]]


def _median_filter(values: List[int], window: int = 5) -> List[int]:
    if len(values) < window:
        return values
    half = window // 2
    out = []
    for i in range(len(values)):
        lo = max(0, i - half)
        hi = min(len(values), i + half + 1)
        seg = sorted(values[lo:hi])
        out.append(seg[len(seg) // 2])
    return out


def parse_gpx_content(xml_bytes: bytes) -> Dict[str, Any]:
    """解析标准 GPX 1.1 文件（兼容 Garmin / Huawei / Keep / Strava 导出）。"""
    root = ET.fromstring(xml_bytes)

    def _strip_ns(tag: str) -> str:
        return tag.split("}", 1)[-1] if "}" in tag else tag

    track_name = "户外跑步训练"
    raw_points: List[Dict[str, Any]] = []

    for elem in root.iter():
        tag = _strip_ns(elem.tag)
        if tag == "name" and elem.text and track_name == "户外跑步训练":
            track_name = elem.text.strip()
        elif tag == "trkpt":
            lat = float(elem.attrib["lat"])
            lng = float(elem.attrib["lon"])
            ele = 0.0
            ts = None
            hr = 0
            for child in elem.iter():
                ctag = _strip_ns(child.tag)
                if ctag == "ele" and child.text:
                    ele = float(child.text.strip())
                elif ctag == "time" and child.text:
                    txt = child.text.strip().replace("Z", "+00:00")
                    try:
                        ts = datetime.fromisoformat(txt)
                    except ValueError:
                        ts = None
                elif ctag == "hr" and child.text:
                    try:
                        hr = int(float(child.text.strip()))
                    except ValueError:
                        hr = 0
            raw_points.append({"lat": lat, "lng": lng, "elevation": ele, "time": ts, "hr": hr})

    if len(raw_points) < 2:
        raise ValueError("GPX 文件轨迹点不足，无法解析有效运动路线。")

    # 若原文件未带心率，基于速度变化合理估算参考心率；若有心率则进行中值去尖峰滤波
    raw_hrs = [p["hr"] for p in raw_points]
    has_real_hr = any(h > 40 for h in raw_hrs)
    if has_real_hr:
        # 填补个别 0 值后做 5 点中值滤波
        last_valid = next((h for h in raw_hrs if h > 40), 145)
        filled = []
        for h in raw_hrs:
            if h > 40:
                last_valid = h
            filled.append(last_valid)
        smooth_hrs = _median_filter(filled, window=5)
        for p, h in zip(raw_points, smooth_hrs):
            p["hr"] = h

    start_ts = raw_points[0]["time"] or datetime.utcnow()
    total_dist = 0.0
    elev_gain = 0.0
    enriched: List[Dict[str, Any]] = []

    for i, p in enumerate(raw_points):
        if i == 0:
            step_dist = 0.0
            dt = 5.0
        else:
            prev = raw_points[i - 1]
            step_dist = haversine_km(prev["lat"], prev["lng"], p["lat"], p["lng"])
            # 过滤明显 GPS 瞬时漂移点（单步 > 120m）
            if step_dist > 0.12:
                step_dist = 0.015
            total_dist += step_dist
            de = p["elevation"] - prev["elevation"]
            if 0.2 < de < 15.0:
                elev_gain += de
            if p["time"] and prev["time"]:
                dt = max((p["time"] - prev["time"]).total_seconds(), 1.0)
            else:
                dt = 5.0

        elapsed = (
            int((p["time"] - start_ts).total_seconds())
            if p["time"] and raw_points[0]["time"]
            else i * 5
        )
        pace = (dt / 60.0) / max(step_dist, 1e-4) if step_dist > 0.002 else 5.8
        pace = round(max(3.0, min(11.5, pace)), 2)

        hr_val = p["hr"]
        if not has_real_hr:
            hr_val = int(max(115, min(182, 178 - (pace - 4.0) * 11)))

        enriched.append(
            {
                "seq_index": i,
                "lat": round(p["lat"], 6),
                "lng": round(p["lng"], 6),
                "elevation": round(p["elevation"], 1),
                "heart_rate": hr_val,
                "pace_min_km": pace,
                "distance_acc_km": round(total_dist, 3),
                "elapsed_sec": max(elapsed, 0),
            }
        )

    duration_sec = max(enriched[-1]["elapsed_sec"], len(enriched) * 5)
    avg_pace = round((duration_sec / 60.0) / max(total_dist, 0.05), 2)
    hrs_all = [p["heart_rate"] for p in enriched]
    avg_hr = int(round(sum(hrs_all) / len(hrs_all)))
    max_hr = max(hrs_all)

    simplified = douglas_peucker(enriched, epsilon=0.00007)

    return {
        "title": track_name,
        "distance_km": round(total_dist, 2),
        "duration_sec": duration_sec,
        "avg_pace_min_km": avg_pace,
        "avg_hr": avg_hr,
        "max_hr": max_hr,
        "elevation_gain_m": round(elev_gain, 1),
        "raw_point_count": len(enriched),
        "simplified_point_count": len(simplified),
        "start_time": start_ts.replace(tzinfo=None) if isinstance(start_ts, datetime) else datetime.utcnow(),
        "points": simplified,
        "all_hrs": hrs_all,
    }


def generate_sample_gpx_bytes(variant: str = "olympic_5k") -> bytes:
    """
    生成标准 GPX 1.1 格式的真实感 5.2km 公园环湖跑步轨迹文件（带海拔起伏与心率漂移），
    用于答辩一键导入验证 GPX 解析、道格拉斯-普克抽稀与心率区间分析。
    """
    center_lat = 40.0168
    center_lng = 116.3924
    total_pts = 240
    start_dt = datetime.utcnow().replace(microsecond=0) - timedelta(hours=3)
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<gpx version="1.1" creator="HealthMotionSystem" '
        'xmlns="http://www.topografix.com/GPX/1/1" '
        'xmlns:gpxtpx="http://www.garmin.com/xmlschemas/TrackPointExtension/v1">',
        "  <trk>",
        "    <name>奥森南园 5.2km 有氧节奏跑 (GPX 实测样例)</name>",
        "    <trkseg>",
    ]

    for i in range(total_pts):
        ratio = i / (total_pts - 1)
        theta = ratio * 2.0 * math.pi
        # 仿真实公园跑道不规则环线（带少量微弯与GPS抖动）
        r_lat = 0.0072 + 0.0014 * math.sin(3 * theta) + 0.0003 * math.cos(7 * theta)
        r_lng = 0.0096 + 0.0018 * math.cos(2 * theta) - 0.0004 * math.sin(5 * theta)
        lat = center_lat + r_lat * math.sin(theta)
        lng = center_lng + r_lng * math.cos(theta)
        ele = 44.0 + 7.5 * math.sin(2.0 * theta) + 2.0 * math.cos(5.0 * theta)
        # 模拟前 1km 热身 -> 中段稳态 -> 后段有氧漂移冲刺的心率曲线
        if ratio < 0.15:
            hr = int(124 + ratio / 0.15 * 24)
        elif ratio < 0.78:
            hr = int(148 + (ratio - 0.15) * 20 + 4 * math.sin(6 * theta))
        else:
            hr = int(162 + (ratio - 0.78) / 0.22 * 18)
        ts = (start_dt + timedelta(seconds=i * 7)).isoformat() + "Z"
        lines.append(
            f'      <trkpt lat="{lat:.6f}" lon="{lng:.6f}">'
            f"<ele>{ele:.1f}</ele><time>{ts}</time>"
            f"<extensions><gpxtpx:TrackPointExtension><gpxtpx:hr>{hr}</gpxtpx:hr></gpxtpx:TrackPointExtension></extensions>"
            f"</trkpt>"
        )

    lines.extend(["    </trkseg>", "  </trk>", "</gpx>"])
    return "\n".join(lines).encode("utf-8")
