"""
毕业论文第 5 章全套自动化对比实验脚本（v3.0 升级版）：
1. 实验一：关节点防抖滤波器横向对比（原始信号 vs 滑动均值 vs 卡尔曼滤波 vs One-Euro Filter：抖动降幅 & 相位滞后）
2. 实验二：5 大运动（深蹲 / 俯卧撑 / 哑铃弯举 / 开合跳 / 平板支撑）自动计数与错姿诊断评测
3. 实验三：RandomForest 12 维运动学特征 5 动作自动分类器混淆矩阵与准确率评测
4. 实验四：真实上传视频（YOLOv8n-Pose CUDA）端到端检测验证
5. 实验五：孤立森林 (IsolationForest+EWMA) vs 传统静态阈值法在个体健康异常检测上的 P/R/F1 对比
"""
from datetime import date, timedelta
import glob
from pathlib import Path
import sys
import numpy as np

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from app.engines.pose.pipeline import run_video_pose_analysis  # noqa: E402
from app.engines.pose.smoothing import (  # noqa: E402
    KalmanFilter1D,
    MovingAverageFilter1D,
    OneEuroFilter1D,
)
from app.engines.pose.classifier import (  # noqa: E402
    CLASSES,
    extract_sequence_features,
    get_exercise_classifier,
)
from app.engines.pose.demo_simulator import _build_exercise_landmarks  # noqa: E402
from app.engines.physiology.anomaly_detector import detect_health_anomalies  # noqa: E402


def _second_diff_energy(seq):
    diffs = [abs(seq[i + 1] - 2.0 * seq[i] + seq[i - 1]) for i in range(1, len(seq) - 1)]
    return sum(d * d for d in diffs) / max(len(diffs), 1)


def _best_lag_frames(clean, filtered, max_lag=6):
    c = np.array(clean) - np.mean(clean)
    f = np.array(filtered) - np.mean(filtered)
    best_lag, best_err = 0, float("inf")
    for lag in range(0, max_lag + 1):
        err = float(np.mean((c[: len(c) - lag] - f[lag:]) ** 2)) if lag > 0 else float(np.mean((c - f) ** 2))
        if err < best_err:
            best_err = err
            best_lag = lag
    return best_lag


def exp1_filter_horizontal_comparison():
    print("=" * 78)
    print("【实验一】关节点角度防抖滤波器横向对比（平滑度 & 相位滞后 @25FPS）")
    print("=" * 78)
    rng = np.random.default_rng(seed=2026)
    fps = 25.0
    n = 150
    ts = [i / fps for i in range(n)]
    clean = [125.0 + 48.0 * np.sin(2.0 * np.pi * t / 2.2) for t in ts]
    noisy = [v + float(rng.normal(0.0, 3.8)) for v in clean]

    raw_e = _second_diff_energy(noisy)
    ma = MovingAverageFilter1D(window=5)
    kf = KalmanFilter1D(process_var=0.4, meas_var=9.0)
    oe = OneEuroFilter1D(min_cutoff=1.8, beta=0.05)

    out_ma = [ma.filter(v, t) for v, t in zip(noisy, ts)]
    out_kf = [kf.filter(v, t) for v, t in zip(noisy, ts)]
    out_oe = [oe.filter(v, t) for v, t in zip(noisy, ts)]

    for name, seq in [
        ("原始未滤波信号", noisy),
        ("滑动均值滤波 (W=5)", out_ma),
        ("一维卡尔曼滤波 (Kalman)", out_kf),
        ("One-Euro 自适应滤波 (本系统)", out_oe),
    ]:
        red = max(0.0, (1.0 - _second_diff_energy(seq) / raw_e) * 100.0)
        rmse = float(np.sqrt(np.mean((np.array(seq) - np.array(clean)) ** 2)))
        lag = _best_lag_frames(clean, seq)
        print(
            f"- {name:<28} | 抖动降幅: -{red:4.1f}% | RMSE(vs真值): {rmse:4.2f}° | 相位滞后: {lag}帧 ({lag*40}ms)"
        )


def exp2_five_exercise_fsm_evaluation():
    print("\n" + "=" * 78)
    print("【实验二】5 大运动 FSM 状态机 / 平板支撑静态计时与错姿诊断评测")
    print("=" * 78)
    for ex in ("squat", "pushup", "curl", "jumping_jack", "plank"):
        res = run_video_pose_analysis(ex, user_weight_kg=69.0, use_demo_sim=True)
        extra = (
            f"有效保持: {res['valid_hold_sec']}s/{res['total_hold_sec']}s"
            if ex == "plank"
            else f"总计: {res['total_reps']}/5 有效: {res['valid_reps']}/3"
        )
        print(
            f"- {res['exercise_label']:<8} | {extra:<22} | 错姿检出: {len(res['errors'])} 处 | "
            f"评分: {res['dtw_score']:>5.1f} | 去抖: -{res['jitter_reduction_pct']:>4.1f}%"
        )


def exp3_auto_classifier_confusion():
    print("\n" + "=" * 78)
    print("【实验三】RandomForest 5 动作自动识别分类器独立测试集混淆矩阵（100 样本）")
    print("=" * 78)
    clf = get_exercise_classifier()
    rng = np.random.default_rng(seed=999)
    mode_variants = {
        "squat": ["good", "shallow", "lean"],
        "pushup": ["good", "shallow", "sag"],
        "curl": ["good", "incomplete", "swing"],
        "jumping_jack": ["good", "low_arm", "narrow_foot"],
        "plank": ["good", "sag", "pike"],
    }
    matrix = {c: {p: 0 for p in CLASSES} for c in CLASSES}
    correct = 0
    total = 0
    for cls_name in CLASSES:
        for i in range(20):
            mode = mode_variants[cls_name][i % 3]
            noise = float(rng.uniform(0.005, 0.015))
            n_frames = int(rng.integers(25, 45))
            seq = []
            for k in range(n_frames):
                t = k / max(n_frames - 1, 1)
                phase_t = (t * float(rng.uniform(0.9, 1.4))) % 1.0 if cls_name != "plank" else t
                lm = _build_exercise_landmarks(cls_name, phase_t, mode)
                flip = i % 2 == 0
                noisy = {
                    j: (
                        float(np.clip((1.0 - x if flip else x) + rng.normal(0, noise), 0.01, 0.99)),
                        float(np.clip(y + rng.normal(0, noise), 0.01, 0.99)),
                        c,
                    )
                    for j, (x, y, c) in lm.items()
                }
                seq.append(noisy)
            pred, _ = clf.predict(seq)
            matrix[cls_name][pred] += 1
            if pred == cls_name:
                correct += 1
            total += 1

    header = "真实\\预测       " + " ".join(f"{c[:6]:>7s}" for c in CLASSES)
    print(header)
    for c in CLASSES:
        row_s = f"{c:<14s} " + " ".join(f"{matrix[c][p]:>7d}" for p in CLASSES)
        print(row_s)
    print(f"独立测试集总体准确率: {correct}/{total} = {correct / total * 100.0:.1f}%")


def exp4_real_uploaded_videos():
    print("\n" + "=" * 78)
    print("【实验四】真实上传视频端到端验证（YOLOv8n-Pose CUDA + 自动分类路由）")
    print("=" * 78)
    uploads = sorted(glob.glob(str(BACKEND_DIR / "storage" / "uploads" / "*.mp4")))
    seen_sizes = set()
    tested = 0
    for path in uploads:
        p = Path(path)
        if p.stat().st_size in seen_sizes:
            continue
        seen_sizes.add(p.stat().st_size)
        if tested >= 3:
            break
        res = run_video_pose_analysis("auto", user_weight_kg=69.0, video_path=p, use_demo_sim=False)
        print(
            f"- {p.name:<28} | 自动识别={res['exercise_type']:<8} | 计数={res['total_reps']} (有效 {res['valid_reps']}) | "
            f"后端={res['detector_backend']} | 时长={res['duration_sec']}s"
        )
        tested += 1
    if tested == 0:
        print("- 暂无本地真实上传视频，跳过。")


def exp5_anomaly_detection_comparison():
    print("\n" + "=" * 78)
    print("【实验五】健康风险预警对比：IsolationForest + EWMA vs 传统静态阈值法")
    print("=" * 78)
    rng = np.random.default_rng(seed=2026)
    n_days = 60
    start = date.today() - timedelta(days=n_days)
    anomaly_days = {14, 28, 41, 52, 57}
    records, y_true = [], []
    for i in range(n_days):
        d = start + timedelta(days=i)
        rhr = int(round(rng.normal(54.0, 1.4)))
        sleep = round(float(np.clip(rng.normal(7.6, 0.35), 6.5, 8.6)), 1)
        trimp = round(float(rng.uniform(25, 62)), 1)
        steps = int(rng.normal(8800, 1200))
        is_anom = i in anomaly_days
        if is_anom:
            rhr = int(round(54 + rng.uniform(9, 13)))
            sleep = round(float(rng.uniform(4.7, 5.5)), 1)
            trimp = round(float(rng.uniform(95, 130)), 1)
        records.append({"metric_date": d, "avg_resting_hr": rhr, "sleep_hours": sleep, "daily_trimp": trimp, "steps": steps})
        y_true.append(1 if is_anom else 0)

    pred_static = [1 if (r["avg_resting_hr"] > 75 or r["sleep_hours"] < 5.0) else 0 for r in records]
    detected = detect_health_anomalies(records)
    detected_dates = {a["metric_date"] for a in detected}
    pred_ours = [1 if r["metric_date"] in detected_dates else 0 for r in records]

    def _metrics(name, y_t, y_p):
        tp = sum(1 for a, b in zip(y_t, y_p) if a == 1 and b == 1)
        fp = sum(1 for a, b in zip(y_t, y_p) if a == 0 and b == 1)
        fn = sum(1 for a, b in zip(y_t, y_p) if a == 1 and b == 0)
        prec = tp / max(tp + fp, 1)
        rec = tp / max(tp + fn, 1)
        f1 = 2 * prec * rec / max(prec + rec, 1e-6)
        print(f"- {name:<28} | Precision: {prec:.3f} | Recall: {rec:.3f} | F1-Score: {f1:.3f}")

    _metrics("传统静态固定阈值法", y_true, pred_static)
    _metrics("本系统 (IsolationForest+EWMA)", y_true, pred_ours)


if __name__ == "__main__":
    exp1_filter_horizontal_comparison()
    exp2_five_exercise_fsm_evaluation()
    exp3_auto_classifier_confusion()
    exp4_real_uploaded_videos()
    exp5_anomaly_detection_comparison()
