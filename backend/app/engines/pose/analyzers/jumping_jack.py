from typing import Tuple

from app.engines.pose.analyzers.base import (
    BaseExerciseAnalyzer,
    DetectedErrorEvent,
    FrameEvaluation,
    LandmarkMap,
    RepSummary,
)
from app.engines.pose.dtw_scorer import score_rep_by_dtw
from app.engines.pose.geometry import calc_angle, euclidean_dist


class JumpingJackAnalyzer(BaseExerciseAnalyzer):
    """
    开合跳（正面全身有氧）分析器：
    - 主角度：肩部外展角（双臂相对躯干平均抬起夹角，自然下垂 ~20°，举高过头 >= 132°）
    - 辅指标：双踝水平开距 / 肩宽比（合拢 ~0.45，标准跳开 >= 1.25）
    - 错姿检测：手臂举起高度不足、双脚开合幅度过小、左右手臂不对称
    """

    exercise_type = "jumping_jack"
    exercise_label = "标准开合跳"
    primary_label = "双臂展开角"
    secondary_label = "双脚开距比"

    def __init__(self) -> None:
        super().__init__()
        self._max_arm_angle: float = 0.0
        self._max_leg_ratio: float = 0.0
        self._max_asym_deg: float = 0.0
        self._worst_open_frame: Tuple[int, float] = (0, 0.0)
        self._worst_asym_frame: Tuple[int, float] = (0, 0.0)

    def compute_metrics(self, lm: LandmarkMap) -> Tuple[float, float, str]:
        ls = lm["left_shoulder"][:2]
        rs = lm["right_shoulder"][:2]
        lh = lm["left_hip"][:2]
        rh = lm["right_hip"][:2]
        lw = lm["left_wrist"][:2]
        rw = lm["right_wrist"][:2]
        la = lm["left_ankle"][:2]
        ra = lm["right_ankle"][:2]

        left_abduction = calc_angle(lh, ls, lw)
        right_abduction = calc_angle(rh, rs, rw)
        avg_arm_angle = (left_abduction + right_abduction) / 2.0

        shoulder_w = max(euclidean_dist(ls, rs), 0.06)
        ankle_dist = abs(la[0] - ra[0])
        leg_ratio = ankle_dist / shoulder_w
        return round(avg_arm_angle, 1), round(leg_ratio, 2), "both"

    def _compute_arm_asymmetry(self, lm: LandmarkMap) -> float:
        l_ang = calc_angle(lm["left_hip"][:2], lm["left_shoulder"][:2], lm["left_wrist"][:2])
        r_ang = calc_angle(lm["right_hip"][:2], lm["right_shoulder"][:2], lm["right_wrist"][:2])
        return abs(l_ang - r_ang)

    def update(
        self, lm: LandmarkMap, frame_index: int, timestamp_sec: float
    ) -> FrameEvaluation:
        arm_angle, leg_ratio, _ = self.compute_metrics(lm)
        asym_deg = self._compute_arm_asymmetry(lm)
        active_errors = []
        highlight_joints = []
        new_event = None
        hint = "手脚同步展开，轻盈落地缓冲"

        if asym_deg > 28.0 and arm_angle > 65.0:
            active_errors.append("左右手臂高度不对称")
            highlight_joints.extend(["left_shoulder", "left_wrist", "right_shoulder", "right_wrist"])
            hint = f"警告：双臂高度差 {asym_deg:.0f}°，请同步抬高！"

        if self.phase == "READY":
            if arm_angle > 52.0:
                self.phase = "ASCENDING"
                self._current_rep_angles = [20.0, arm_angle]
                self._max_arm_angle = arm_angle
                self._max_leg_ratio = leg_ratio
                self._max_asym_deg = asym_deg
                self._worst_open_frame = (frame_index, timestamp_sec)
                self._worst_asym_frame = (frame_index, timestamp_sec)
                self._current_rep_errors = {}

        elif self.phase in ("ASCENDING", "BOTTOM", "DESCENDING"):
            self._current_rep_angles.append(arm_angle)
            if arm_angle > self._max_arm_angle:
                self._max_arm_angle = arm_angle
                self._worst_open_frame = (frame_index, timestamp_sec)
            if leg_ratio > self._max_leg_ratio:
                self._max_leg_ratio = leg_ratio
            if asym_deg > self._max_asym_deg:
                self._max_asym_deg = asym_deg
                self._worst_asym_frame = (frame_index, timestamp_sec)

            if self.phase == "ASCENDING" and arm_angle >= 125.0:
                self.phase = "BOTTOM"  # 展开顶峰阶段
            elif self.phase in ("ASCENDING", "BOTTOM") and arm_angle < self._max_arm_angle - 16.0:
                self.phase = "DESCENDING"

            # 实时捕捉明显左右失衡
            if asym_deg > 28.0 and "ARM_ASYMMETRY" not in self._current_rep_errors and arm_angle > 70.0:
                evt = DetectedErrorEvent(
                    rep_index=self.total_reps + 1,
                    timestamp_sec=round(timestamp_sec, 2),
                    frame_index=frame_index,
                    error_code="ARM_ASYMMETRY",
                    error_name="开合跳左右手臂不对称",
                    measured_value=round(asym_deg, 1),
                    threshold_value=28.0,
                    unit="°",
                    severity="medium",
                    suggestion="保持双肩放松下沉，镜前练习确保双手同步经体侧划弧举过头顶。",
                    highlight_joints=["left_shoulder", "left_wrist", "right_shoulder", "right_wrist"],
                )
                self._current_rep_errors["ARM_ASYMMETRY"] = evt
                self.error_events.append(evt)
                new_event = evt

            # 回到双臂合拢姿态，完成一次开合跳周期
            if arm_angle < 42.0 and len(self._current_rep_angles) >= 7:
                self.total_reps += 1
                rep_idx = self.total_reps
                penalty = 0.0

                if self._max_arm_angle < 126.0:
                    err_frame, err_ts = self._worst_open_frame
                    evt = DetectedErrorEvent(
                        rep_index=rep_idx,
                        timestamp_sec=round(err_ts, 2),
                        frame_index=err_frame,
                        error_code="ARM_LOW",
                        error_name="开合跳手臂展开高度不足",
                        measured_value=round(self._max_arm_angle, 1),
                        threshold_value=126.0,
                        unit="°",
                        severity="medium",
                        suggestion="顶峰时双臂应完全伸展举过头顶（肩外展角 >= 130°），提高心肺燃脂效率。",
                        highlight_joints=["left_shoulder", "left_elbow", "left_wrist", "right_shoulder", "right_elbow", "right_wrist"],
                    )
                    self._current_rep_errors["ARM_LOW"] = evt
                    self.error_events.append(evt)
                    if new_event is None:
                        new_event = evt
                    penalty += 15.0

                if self._max_leg_ratio < 1.15:
                    err_frame, err_ts = self._worst_open_frame
                    evt = DetectedErrorEvent(
                        rep_index=rep_idx,
                        timestamp_sec=round(err_ts, 2),
                        frame_index=err_frame,
                        error_code="FOOT_NARROW",
                        error_name="开合跳双脚开距过窄",
                        measured_value=round(self._max_leg_ratio, 2),
                        threshold_value=1.15,
                        unit="x肩宽",
                        severity="high",
                        suggestion="跳开时双脚应明显宽于肩宽（>= 1.25 倍肩宽），前脚掌轻盈落地保护膝踝。",
                        highlight_joints=["left_hip", "left_knee", "left_ankle", "right_hip", "right_knee", "right_ankle"],
                    )
                    self._current_rep_errors["FOOT_NARROW"] = evt
                    self.error_events.append(evt)
                    if new_event is None:
                        new_event = evt
                    penalty += 16.0

                if "ARM_ASYMMETRY" in self._current_rep_errors:
                    self._current_rep_errors["ARM_ASYMMETRY"].rep_index = rep_idx
                    penalty += 10.0

                err_codes = list(self._current_rep_errors.keys())
                is_valid = len(err_codes) == 0
                if is_valid:
                    self.valid_reps += 1
                else:
                    self.invalid_reps += 1

                rep_score = score_rep_by_dtw(
                    self._current_rep_angles, self.exercise_type, penalty
                )
                self.rep_summaries.append(
                    RepSummary(
                        rep_index=rep_idx,
                        is_valid=is_valid,
                        dtw_score=rep_score,
                        min_primary_angle=round(self._max_arm_angle, 1),
                        max_secondary_metric=round(self._max_leg_ratio, 2),
                        error_codes=err_codes,
                    )
                )
                self.phase = "READY"
                self._current_rep_angles = []

        return FrameEvaluation(
            primary_angle=arm_angle,
            secondary_angle=leg_ratio,
            phase=self.phase,
            rep_count=self.total_reps,
            valid_reps=self.valid_reps,
            active_errors=active_errors,
            highlight_joints=highlight_joints,
            new_error_event=new_event,
            hud_hint=hint,
        )
