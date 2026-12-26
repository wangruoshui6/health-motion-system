"""
基于运动学特征工程 + Scikit-learn RandomForest 的动作自动识别分类器。
无需用户手动选择动作类型，自动从人体骨骼时序序列提取 12 维不变性运动特征并输出 5 类概率分布。
"""
import math
from typing import Dict, List, Tuple
import numpy as np
from sklearn.ensemble import RandomForestClassifier

from app.engines.pose.analyzers.base import LandmarkMap
from app.engines.pose.geometry import calc_angle, euclidean_dist

CLASSES = ["squat", "pushup", "curl", "jumping_jack", "plank"]


def extract_sequence_features(landmarks_seq: List[LandmarkMap]) -> np.ndarray:
    """
    从一段骨骼关键点序列中提取 12 维运动学统计特征（对分辨率、拍摄距离与左右朝向具有不变性）：
    0. torso_horizontal_ratio: 躯干水平程度 (|dx| / (|dx|+|dy|)) -> 区分俯卧类 vs 站立类
    1. knee_angle_mean, 2. knee_angle_rom: 膝角均值与活动范围 (P95-P5)
    3. elbow_angle_mean, 4. elbow_angle_rom: 肘角均值与活动范围
    5. arm_abduction_mean, 6. arm_abduction_rom: 双臂外展角均值与活动范围
    7. ankle_ratio_mean, 8. ankle_ratio_rom: 双脚间距/肩宽比均值与范围
    9. wrist_above_shoulder_frac: 手腕高于肩膀的时间占比
    10. hip_y_rom: 髋部垂直起伏相对躯干长度比 -> 区分深蹲/俯卧撑 vs 弯举/平板
    11. torso_line_std: 肩-髋-踝身体直线角波动标准差
    """
    valid = [lm for lm in landmarks_seq if lm is not None]
    if len(valid) < 4:
        return np.zeros(12, dtype=float)

    torso_horiz = []
    knees, elbows, abds, ankle_ratios, hip_ys, body_lines = [], [], [], [], [], []
    wrist_above = 0

    for lm in valid:
        ls, rs = lm["left_shoulder"][:2], lm["right_shoulder"][:2]
        le, re = lm["left_elbow"][:2], lm["right_elbow"][:2]
        lw, rw = lm["left_wrist"][:2], lm["right_wrist"][:2]
        lh, rh = lm["left_hip"][:2], lm["right_hip"][:2]
        lk, rk = lm["left_knee"][:2], lm["right_knee"][:2]
        la, ra = lm["left_ankle"][:2], lm["right_ankle"][:2]

        # 取置信度更高一侧算侧视特征
        l_conf = lm["left_shoulder"][2] + lm["left_hip"][2] + lm["left_knee"][2]
        r_conf = lm["right_shoulder"][2] + lm["right_hip"][2] + lm["right_knee"][2]
        s, e, w, h, k, a = (ls, le, lw, lh, lk, la) if l_conf >= r_conf else (rs, re, rw, rh, rk, ra)

        dx, dy = abs(s[0] - h[0]), abs(s[1] - h[1])
        torso_horiz.append(dx / max(dx + dy, 1e-4))
        knees.append(calc_angle(h, k, a))
        elbows.append(calc_angle(s, e, w))
        abds.append((calc_angle(lh, ls, lw) + calc_angle(rh, rs, rw)) / 2.0)

        # 使用双肩距离或躯干高作为尺度基准（侧拍时双肩距很小，需下界保护）
        scale_ref = max(euclidean_dist(ls, rs), euclidean_dist(s, h) * 0.45, 0.08)
        ankle_ratios.append(abs(la[0] - ra[0]) / scale_ref)
        hip_ys.append(h[1])
        body_lines.append(calc_angle(s, h, a))
        if (lw[1] < ls[1] - 0.03) or (rw[1] < rs[1] - 0.03):
            wrist_above += 1

    def _rom(arr):
        return float(np.percentile(arr, 95) - np.percentile(arr, 5))

    torso_len_est = max(np.mean([euclidean_dist(lm["left_shoulder"][:2], lm["left_hip"][:2]) for lm in valid]), 0.12)
    return np.array(
        [
            float(np.mean(torso_horiz)),
            float(np.mean(knees)),
            _rom(knees),
            float(np.mean(elbows)),
            _rom(elbows),
            float(np.mean(abds)),
            _rom(abds),
            float(np.mean(ankle_ratios)),
            _rom(ankle_ratios),
            wrist_above / len(valid),
            _rom(hip_ys) / torso_len_est,
            float(np.std(body_lines)),
        ],
        dtype=float,
    )


class ExerciseAutoClassifier:
    """在首次调用时使用生物力学多变体噪声样本训练轻量级 RandomForest（耗时 < 120ms）。"""

    def __init__(self) -> None:
        self._model: RandomForestClassifier | None = None

    def _ensure_trained(self) -> None:
        if self._model is not None:
            return
        from app.engines.pose.demo_simulator import _build_exercise_landmarks

        rng = np.random.default_rng(seed=2026)
        X: List[np.ndarray] = []
        y: List[str] = []

        mode_variants = {
            "squat": ["good", "shallow", "lean"],
            "pushup": ["good", "shallow", "sag"],
            "curl": ["good", "incomplete", "swing"],
            "jumping_jack": ["good", "low_arm", "narrow_foot"],
            "plank": ["good", "sag", "pike"],
        }

        for cls_name in CLASSES:
            variants = mode_variants[cls_name]
            for sample_idx in range(36):
                mode = variants[sample_idx % len(variants)]
                noise_std = float(rng.uniform(0.002, 0.011))
                n_frames = int(rng.integers(24, 52))
                seq: List[LandmarkMap] = []
                for i in range(n_frames):
                    t = (i / max(n_frames - 1, 1))
                    # 加入相位偏移与速度变化增强泛化
                    phase_t = (t * float(rng.uniform(0.95, 1.35))) % 1.0 if cls_name != "plank" else t
                    lm = _build_exercise_landmarks(cls_name, phase_t, mode)
                    # 随机左右翻转增强朝向不变性
                    flip = sample_idx % 2 == 1
                    noisy: LandmarkMap = {}
                    for k, (px, py, c) in lm.items():
                        nx = (1.0 - px) if flip else px
                        nx = float(np.clip(nx + rng.normal(0.0, noise_std), 0.01, 0.99))
                        ny = float(np.clip(py + rng.normal(0.0, noise_std), 0.01, 0.99))
                        noisy[k] = (nx, ny, c)
                    seq.append(noisy)
                X.append(extract_sequence_features(seq))
                y.append(cls_name)

        clf = RandomForestClassifier(n_estimators=120, max_depth=8, random_state=42)
        clf.fit(np.vstack(X), y)
        self._model = clf

    def predict(self, landmarks_seq: List[LandmarkMap]) -> Tuple[str, Dict[str, float]]:
        self._ensure_trained()
        feats = extract_sequence_features(landmarks_seq).reshape(1, -1)
        probs = self._model.predict_proba(feats)[0]
        prob_map = {
            cls: round(float(p) * 100.0, 1)
            for cls, p in zip(self._model.classes_, probs)
        }
        best_cls = max(prob_map, key=prob_map.get)
        return best_cls, prob_map


_CLASSIFIER_SINGLETON: ExerciseAutoClassifier | None = None


def get_exercise_classifier() -> ExerciseAutoClassifier:
    global _CLASSIFIER_SINGLETON
    if _CLASSIFIER_SINGLETON is None:
        _CLASSIFIER_SINGLETON = ExerciseAutoClassifier()
    return _CLASSIFIER_SINGLETON
