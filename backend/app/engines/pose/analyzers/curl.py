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


class CurlAnalyzer(BaseExerciseAnalyzer):
    """
    哑铃弯举分析器：
    - 主角度：肩-肘-腕夹角（下垂 ~162°，顶峰收缩 <= 52°）
    - 辅指标：肘关节相对躯干长度的水平偏移百分比（标准 <= 18%）
    - 错姿检测：大臂借力晃动、顶峰收缩不充分
    """

    exercise_type = "curl"
    exercise_label = "标准哑铃弯举"
    primary_label = "肘关节夹角"
    secondary_label = "肘部偏移比(%)"

    def __init__(self) -> None:
        super().__init__()
        self._min_elbow_angle: float = 180.0
        self._max_drift_pct: float = 0.0
        self._worst_top_frame: Tuple[int, float] = (0, 0.0)

    def compute_metrics(self, lm: LandmarkMap) -> Tuple[float, float, str]:
        side = self._pick_side(lm)
        shoulder = lm[f"{side}_shoulder"][:2]
        elbow = lm[f"{side}_elbow"][:2]
        wrist = lm[f"{side}_wrist"][:2]
        hip = lm[f"{side}_hip"][:2]

        elbow_angle = calc_angle(shoulder, elbow, wrist)
        torso_len = max(euclidean_dist(shoulder, hip), 1e-4)
        drift_pct = (abs(elbow[0] - shoulder[0]) / torso_len) * 100.0
        return round(elbow_angle, 1), round(drift_pct, 1), side

    def update(
        self, lm: LandmarkMap, frame_index: int, timestamp_sec: float
    ) -> FrameEvaluation:
        elbow_angle, drift_pct, side = self.compute_metrics(lm)
        active_errors = []
        highlight_joints = []
        new_event = None
        hint = "大臂贴紧躯干，控制离心下放"

        if drift_pct > 22.0 and elbow_angle < 140.0:
            active_errors.append("大臂前甩借力")
            highlight_joints.extend([f"{side}_shoulder", f"{side}_elbow"])
            hint = f"警告：肘部偏移 {drift_pct:.0f}%，请固定大臂避免借力！"

        if self.phase == "READY":
            if elbow_angle < 138.0:
                self.phase = "ASCENDING"
                self._current_rep_angles = [162.0, elbow_angle]
                self._min_elbow_angle = elbow_angle
                self._max_drift_pct = drift_pct
                self._worst_top_frame = (frame_index, timestamp_sec)
                self._current_rep_errors = {}

        elif self.phase in ("ASCENDING", "BOTTOM", "DESCENDING"):
            self._current_rep_angles.append(elbow_angle)
            if elbow_angle < self._min_elbow_angle:
                self._min_elbow_angle = elbow_angle
                self._worst_top_frame = (frame_index, timestamp_sec)
            if drift_pct > self._max_drift_pct:
                self._max_drift_pct = drift_pct

            if self.phase == "ASCENDING" and elbow_angle <= 60.0:
                self.phase = "BOTTOM"
            elif self.phase in ("ASCENDING", "BOTTOM") and elbow_angle > self._min_elbow_angle + 14.0:
                self.phase = "DESCENDING"

            if drift_pct > 22.0 and "ELBOW_SWING" not in self._current_rep_errors:
                evt = DetectedErrorEvent(
                    rep_index=self.total_reps + 1,
                    timestamp_sec=round(timestamp_sec, 2),
                    frame_index=frame_index,
                    error_code="ELBOW_SWING",
                    error_name="哑铃弯举大臂借力晃动",
                    measured_value=round(drift_pct, 1),
                    threshold_value=22.0,
                    unit="%",
                    severity="high",
                    suggestion="将上臂自然贴紧身体两侧，仅以肘关节为轴弯曲前臂，必要时适当降低哑铃重量。",
                    highlight_joints=[f"{side}_shoulder", f"{side}_elbow"],
                )
                self._current_rep_errors["ELBOW_SWING"] = evt
                self.error_events.append(evt)
                new_event = evt

            if elbow_angle > 148.0 and len(self._current_rep_angles) >= 8:
                self.total_reps += 1
                rep_idx = self.total_reps
                penalty = 0.0

                if self._min_elbow_angle > 65.0:
                    err_frame, err_ts = self._worst_top_frame
                    evt = DetectedErrorEvent(
                        rep_index=rep_idx,
                        timestamp_sec=round(err_ts, 2),
                        frame_index=err_frame,
                        error_code="INCOMPLETE_CURL",
                        error_name="弯举顶峰收缩不充分",
                        measured_value=round(self._min_elbow_angle, 1),
                        threshold_value=60.0,
                        unit="°",
                        severity="medium",
                        suggestion="弯举至顶峰时肘角应达到 45°~55° 并停顿 0.5 秒，充分挤压肱二头肌。",
                        highlight_joints=[f"{side}_shoulder", f"{side}_elbow", f"{side}_wrist"],
                    )
                    self._current_rep_errors["INCOMPLETE_CURL"] = evt
                    self.error_events.append(evt)
                    if new_event is None:
                        new_event = evt
                    penalty += 12.0

                if "ELBOW_SWING" in self._current_rep_errors:
                    self._current_rep_errors["ELBOW_SWING"].rep_index = rep_idx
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
                        max_secondary_metric=round(self._max_drift_pct, 1),
                        error_codes=err_codes,
                    )
                )
                self.phase = "READY"
                self._current_rep_angles = []

        return FrameEvaluation(
            primary_angle=elbow_angle,
            secondary_angle=drift_pct,
            phase=self.phase,
            rep_count=self.total_reps,
            valid_reps=self.valid_reps,
            active_errors=active_errors,
            highlight_joints=highlight_joints,
            new_error_event=new_event,
            hud_hint=hint,
        )
