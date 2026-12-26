from typing import Tuple

from app.engines.pose.analyzers.base import (
    BaseExerciseAnalyzer,
    DetectedErrorEvent,
    FrameEvaluation,
    LandmarkMap,
    RepSummary,
)
from app.engines.pose.dtw_scorer import score_rep_by_dtw
from app.engines.pose.geometry import calc_angle, calc_vertical_inclination


class SquatAnalyzer(BaseExerciseAnalyzer):
    """
    深蹲动作分析器：
    - 主角度：髋-膝-踝夹角（站立 ~172°，标准下蹲 <= 98°）
    - 辅指标：躯干前倾角（肩-髋相对竖直线倾角，标准 <= 38°）
    - 常见错姿检测：下蹲深度不足、躯干过度前倾（弯腰代偿）
    """

    exercise_type = "squat"
    exercise_label = "标准深蹲"
    primary_label = "膝关节夹角"
    secondary_label = "躯干前倾角"

    def __init__(self) -> None:
        super().__init__()
        self._min_knee_angle: float = 180.0
        self._max_torso_lean: float = 0.0
        self._worst_depth_frame: Tuple[int, float] = (0, 0.0)
        self._worst_lean_frame: Tuple[int, float] = (0, 0.0)

    def compute_metrics(self, lm: LandmarkMap) -> Tuple[float, float, str]:
        side = self._pick_side(lm)
        shoulder = lm[f"{side}_shoulder"][:2]
        hip = lm[f"{side}_hip"][:2]
        knee = lm[f"{side}_knee"][:2]
        ankle = lm[f"{side}_ankle"][:2]

        knee_angle = calc_angle(hip, knee, ankle)
        torso_lean = calc_vertical_inclination(shoulder, hip)
        return round(knee_angle, 1), round(torso_lean, 1), side

    def update(
        self, lm: LandmarkMap, frame_index: int, timestamp_sec: float
    ) -> FrameEvaluation:
        knee_angle, torso_lean, side = self.compute_metrics(lm)
        active_errors = []
        highlight_joints = []
        new_event = None
        hint = "姿态标准，保持核心收紧"

        # 实时姿态警告
        if torso_lean > 42.0 and knee_angle < 150.0:
            active_errors.append("躯干过度前倾")
            highlight_joints.extend([f"{side}_shoulder", f"{side}_hip"])
            hint = f"警告：弯腰前倾 {torso_lean:.0f}°，请抬头挺胸！"

        # 状态机迁移
        if self.phase == "READY":
            if knee_angle < 148.0:
                self.phase = "DESCENDING"
                self._current_rep_angles = [172.0, knee_angle]
                self._min_knee_angle = knee_angle
                self._max_torso_lean = torso_lean
                self._worst_depth_frame = (frame_index, timestamp_sec)
                self._worst_lean_frame = (frame_index, timestamp_sec)
                self._current_rep_errors = {}

        elif self.phase in ("DESCENDING", "BOTTOM", "ASCENDING"):
            self._current_rep_angles.append(knee_angle)
            if knee_angle < self._min_knee_angle:
                self._min_knee_angle = knee_angle
                self._worst_depth_frame = (frame_index, timestamp_sec)
            if torso_lean > self._max_torso_lean:
                self._max_torso_lean = torso_lean
                self._worst_lean_frame = (frame_index, timestamp_sec)

            if self.phase == "DESCENDING" and knee_angle <= 105.0:
                self.phase = "BOTTOM"
            elif self.phase in ("DESCENDING", "BOTTOM") and knee_angle > self._min_knee_angle + 12.0:
                self.phase = "ASCENDING"

            # 实时记录严重弯腰瞬间（在动作过程中抓拍最清晰）
            if (
                torso_lean > 42.0
                and "TORSO_LEAN" not in self._current_rep_errors
                and knee_angle < 130.0
            ):
                evt = DetectedErrorEvent(
                    rep_index=self.total_reps + 1,
                    timestamp_sec=round(timestamp_sec, 2),
                    frame_index=frame_index,
                    error_code="TORSO_LEAN",
                    error_name="深蹲躯干过度前倾（弯腰代偿）",
                    measured_value=round(torso_lean, 1),
                    threshold_value=42.0,
                    unit="°",
                    severity="high",
                    suggestion="核心收紧、视线平视前方，下蹲时保持胸部抬起，避免腰椎承受过高剪切力。",
                    highlight_joints=[f"{side}_shoulder", f"{side}_hip"],
                )
                self._current_rep_errors["TORSO_LEAN"] = evt
                self.error_events.append(evt)
                new_event = evt

            # 完成一次起立周期
            if knee_angle > 158.0 and len(self._current_rep_angles) >= 8:
                self.total_reps += 1
                rep_idx = self.total_reps
                penalty = 0.0

                # 判定深度不足（半蹲）
                if self._min_knee_angle > 106.0:
                    err_frame, err_ts = self._worst_depth_frame
                    evt = DetectedErrorEvent(
                        rep_index=rep_idx,
                        timestamp_sec=round(err_ts, 2),
                        frame_index=err_frame,
                        error_code="DEPTH_INSUFFICIENT",
                        error_name="深蹲下蹲深度不足（半蹲）",
                        measured_value=round(self._min_knee_angle, 1),
                        threshold_value=105.0,
                        unit="°",
                        severity="medium",
                        suggestion="建议下蹲至大腿基本平行地面（膝关节夹角 <= 100°），充分激活臀腿肌群。",
                        highlight_joints=[f"{side}_hip", f"{side}_knee", f"{side}_ankle"],
                    )
                    self._current_rep_errors["DEPTH_INSUFFICIENT"] = evt
                    self.error_events.append(evt)
                    if new_event is None:
                        new_event = evt
                    penalty += 14.0

                if "TORSO_LEAN" in self._current_rep_errors:
                    self._current_rep_errors["TORSO_LEAN"].rep_index = rep_idx
                    penalty += 18.0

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
                        min_primary_angle=round(self._min_knee_angle, 1),
                        max_secondary_metric=round(self._max_torso_lean, 1),
                        error_codes=err_codes,
                    )
                )
                self.phase = "READY"
                self._current_rep_angles = []

        return FrameEvaluation(
            primary_angle=knee_angle,
            secondary_angle=torso_lean,
            phase=self.phase,
            rep_count=self.total_reps,
            valid_reps=self.valid_reps,
            active_errors=active_errors,
            highlight_joints=highlight_joints,
            new_error_event=new_event,
            hud_hint=hint,
        )
