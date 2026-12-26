from typing import Tuple

from app.engines.pose.analyzers.base import (
    BaseExerciseAnalyzer,
    DetectedErrorEvent,
    FrameEvaluation,
    LandmarkMap,
    RepSummary,
)
from app.engines.pose.dtw_scorer import score_rep_by_dtw
from app.engines.pose.geometry import calc_angle


class PushupAnalyzer(BaseExerciseAnalyzer):
    """
    俯卧撑动作分析器：
    - 主角度：肩-肘-腕夹角（撑起 ~168°，下放到位 <= 95°）
    - 辅指标：肩-髋-踝身体直线角（标准 162°~180°）
    - 错姿检测：下放幅度不足、塌腰/撅臀代偿
    """

    exercise_type = "pushup"
    exercise_label = "标准俯卧撑"
    primary_label = "肘关节夹角"
    secondary_label = "身体直线角"

    def __init__(self) -> None:
        super().__init__()
        self._min_elbow_angle: float = 180.0
        self._min_body_line: float = 180.0
        self._worst_depth_frame: Tuple[int, float] = (0, 0.0)

    def compute_metrics(self, lm: LandmarkMap) -> Tuple[float, float, str]:
        side = self._pick_side(lm)
        shoulder = lm[f"{side}_shoulder"][:2]
        elbow = lm[f"{side}_elbow"][:2]
        wrist = lm[f"{side}_wrist"][:2]
        hip = lm[f"{side}_hip"][:2]
        ankle = lm[f"{side}_ankle"][:2]

        elbow_angle = calc_angle(shoulder, elbow, wrist)
        body_line = calc_angle(shoulder, hip, ankle)
        return round(elbow_angle, 1), round(body_line, 1), side

    def update(
        self, lm: LandmarkMap, frame_index: int, timestamp_sec: float
    ) -> FrameEvaluation:
        elbow_angle, body_line, side = self.compute_metrics(lm)
        active_errors = []
        highlight_joints = []
        new_event = None
        hint = "身体保持一条直线，稳定下放"

        if body_line < 156.0:
            active_errors.append("核心失稳（塌腰/撅臀）")
            highlight_joints.extend([f"{side}_shoulder", f"{side}_hip", f"{side}_ankle"])
            hint = f"警告：身体直线角 {body_line:.0f}°，请收紧腹臀防塌腰！"

        if self.phase == "READY":
            if elbow_angle < 145.0:
                self.phase = "DESCENDING"
                self._current_rep_angles = [168.0, elbow_angle]
                self._min_elbow_angle = elbow_angle
                self._min_body_line = body_line
                self._worst_depth_frame = (frame_index, timestamp_sec)
                self._current_rep_errors = {}

        elif self.phase in ("DESCENDING", "BOTTOM", "ASCENDING"):
            self._current_rep_angles.append(elbow_angle)
            if elbow_angle < self._min_elbow_angle:
                self._min_elbow_angle = elbow_angle
                self._worst_depth_frame = (frame_index, timestamp_sec)
            if body_line < self._min_body_line:
                self._min_body_line = body_line

            if self.phase == "DESCENDING" and elbow_angle <= 98.0:
                self.phase = "BOTTOM"
            elif self.phase in ("DESCENDING", "BOTTOM") and elbow_angle > self._min_elbow_angle + 12.0:
                self.phase = "ASCENDING"

            if body_line < 156.0 and "HIP_SAG" not in self._current_rep_errors:
                evt = DetectedErrorEvent(
                    rep_index=self.total_reps + 1,
                    timestamp_sec=round(timestamp_sec, 2),
                    frame_index=frame_index,
                    error_code="HIP_SAG",
                    error_name="俯卧撑塌腰/核心失稳",
                    measured_value=round(body_line, 1),
                    threshold_value=160.0,
                    unit="°",
                    severity="high",
                    suggestion="收紧腹部与臀大肌，使头、肩、髋、踝保持同一平面（>= 162°），避免下背受压。",
                    highlight_joints=[f"{side}_shoulder", f"{side}_hip", f"{side}_ankle"],
                )
                self._current_rep_errors["HIP_SAG"] = evt
                self.error_events.append(evt)
                new_event = evt

            if elbow_angle > 155.0 and len(self._current_rep_angles) >= 8:
                self.total_reps += 1
                rep_idx = self.total_reps
                penalty = 0.0

                if self._min_elbow_angle > 102.0:
                    err_frame, err_ts = self._worst_depth_frame
                    evt = DetectedErrorEvent(
                        rep_index=rep_idx,
                        timestamp_sec=round(err_ts, 2),
                        frame_index=err_frame,
                        error_code="ELBOW_DEPTH_INSUFFICIENT",
                        error_name="俯卧撑下放幅度不足",
                        measured_value=round(self._min_elbow_angle, 1),
                        threshold_value=98.0,
                        unit="°",
                        severity="medium",
                        suggestion="下放至大臂与地面平行（肘角 <= 95°）再推起，避免半程敷衍。",
                        highlight_joints=[f"{side}_shoulder", f"{side}_elbow", f"{side}_wrist"],
                    )
                    self._current_rep_errors["ELBOW_DEPTH_INSUFFICIENT"] = evt
                    self.error_events.append(evt)
                    if new_event is None:
                        new_event = evt
                    penalty += 14.0

                if "HIP_SAG" in self._current_rep_errors:
                    self._current_rep_errors["HIP_SAG"].rep_index = rep_idx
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
                        min_primary_angle=round(self._min_elbow_angle, 1),
                        max_secondary_metric=round(self._min_body_line, 1),
                        error_codes=err_codes,
                    )
                )
                self.phase = "READY"
                self._current_rep_angles = []

        return FrameEvaluation(
            primary_angle=elbow_angle,
            secondary_angle=body_line,
            phase=self.phase,
            rep_count=self.total_reps,
            valid_reps=self.valid_reps,
            active_errors=active_errors,
            highlight_joints=highlight_joints,
            new_error_event=new_event,
            hud_hint=hint,
        )
