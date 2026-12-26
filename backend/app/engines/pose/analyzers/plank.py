from typing import Tuple

from app.engines.pose.analyzers.base import (
    BaseExerciseAnalyzer,
    DetectedErrorEvent,
    FrameEvaluation,
    LandmarkMap,
    RepSummary,
)
from app.engines.pose.geometry import calc_angle


class PlankAnalyzer(BaseExerciseAnalyzer):
    """
    平板支撑（静态等长保持计时型）分析器：
    区别于传统“计数型”动作，采用有效保持秒数计时 + 核心失稳实时告警：
    - 主角度：肩-髋-踝身体直线角（标准 162°~180°）
    - 辅指标：肩-肘-腕肘支撑夹角（标准 ~90°）
    - 错姿检测：塌腰（髋部低于肩踝连线）、撅臀（髋部明显抬高）
    """

    exercise_type = "plank"
    exercise_label = "标准平板支撑"
    primary_label = "身体直线角"
    secondary_label = "肘支撑夹角"

    def __init__(self) -> None:
        super().__init__()
        self._last_ts: float | None = None
        self.total_hold_sec: float = 0.0
        self.valid_hold_sec: float = 0.0
        self._active_err_code: str | None = None
        self._captured_codes: set[str] = set()
        self._seg_angles: list[float] = []
        self._seg_valid_frames: int = 0
        self._seg_total_frames: int = 0
        self._seg_errors: list[str] = []
        self._last_seg_idx: int = 0

    def compute_metrics(self, lm: LandmarkMap) -> Tuple[float, float, str]:
        side = self._pick_side(lm)
        shoulder = lm[f"{side}_shoulder"][:2]
        elbow = lm[f"{side}_elbow"][:2]
        wrist = lm[f"{side}_wrist"][:2]
        hip = lm[f"{side}_hip"][:2]
        ankle = lm[f"{side}_ankle"][:2]

        body_line = calc_angle(shoulder, hip, ankle)
        elbow_angle = calc_angle(shoulder, elbow, wrist)
        return round(body_line, 1), round(elbow_angle, 1), side

    def _hip_vertical_deviation(self, lm: LandmarkMap, side: str) -> float:
        """
        判断髋部相对肩-踝连线的竖直偏移（图像 y 向下）：
        > 0 表示髋部下沉（塌腰）；< 0 表示髋部抬高（撅臀）。
        """
        sx, sy = lm[f"{side}_shoulder"][:2]
        hx, hy = lm[f"{side}_hip"][:2]
        ax, ay = lm[f"{side}_ankle"][:2]
        if abs(sx - ax) < 1e-4:
            return 0.0
        t = (hx - sx) / (ax - sx)
        line_y = sy + t * (ay - sy)
        return hy - line_y

    def _flush_segment(self, seg_idx: int) -> None:
        if self._seg_total_frames == 0:
            return
        valid_ratio = self._seg_valid_frames / self._seg_total_frames
        score = round(max(30.0, min(100.0, 100.0 * valid_ratio * 0.85 + 15.0 * (1.0 - min(1.0, max(0.0, (175.0 - sum(self._seg_angles) / len(self._seg_angles)) / 30.0))))), 1)
        is_valid = valid_ratio >= 0.78 and not self._seg_errors
        self.total_reps += 1
        if is_valid:
            self.valid_reps += 1
        else:
            self.invalid_reps += 1
        self.rep_summaries.append(
            RepSummary(
                rep_index=seg_idx,
                is_valid=is_valid,
                dtw_score=score,
                min_primary_angle=round(min(self._seg_angles), 1),
                max_secondary_metric=round(valid_ratio * 100.0, 1),
                error_codes=list(dict.fromkeys(self._seg_errors)),
            )
        )
        self._seg_angles = []
        self._seg_valid_frames = 0
        self._seg_total_frames = 0
        self._seg_errors = []

    def update(
        self, lm: LandmarkMap, frame_index: int, timestamp_sec: float
    ) -> FrameEvaluation:
        body_line, elbow_angle, side = self.compute_metrics(lm)
        hip_dev = self._hip_vertical_deviation(lm, side)

        dt = 0.04 if self._last_ts is None else min(0.25, max(0.0, timestamp_sec - self._last_ts))
        self._last_ts = timestamp_sec
        self.total_hold_sec += dt

        active_errors = []
        highlight_joints = []
        new_event = None
        is_frame_valid = True
        hint = f"核心稳定保持中 · 有效计时 {self.valid_hold_sec:.1f}s"

        if body_line < 160.0:
            is_frame_valid = False
            highlight_joints.extend([f"{side}_shoulder", f"{side}_hip", f"{side}_ankle"])
            if hip_dev > 0.02:
                code = "PLANK_HIP_SAG"
                err_name = "平板支撑塌腰代偿"
                hint = f"警告：塌腰（直线角 {body_line:.0f}°），收紧腹部！有效计时暂停"
                suggestion = "夹紧臀部并收紧下腹（骨盆微后倾），避免腰椎下沉承压，有效计时将在恢复平直后继续。"
            else:
                code = "PLANK_HIP_PIKE"
                err_name = "平板支撑撅臀过高"
                hint = f"警告：撅臀（直线角 {body_line:.0f}°），下压骨盆！有效计时暂停"
                suggestion = "将臀部适当下沉至与肩、脚踝呈一条直线（>= 162°），让核心而非肩部承担主要张力。"

            active_errors.append(err_name)
            self._seg_errors.append(code)
            if code not in self._captured_codes:
                evt = DetectedErrorEvent(
                    rep_index=self._last_seg_idx + 1,
                    timestamp_sec=round(timestamp_sec, 2),
                    frame_index=frame_index,
                    error_code=code,
                    error_name=err_name,
                    measured_value=round(body_line, 1),
                    threshold_value=160.0,
                    unit="°",
                    severity="high",
                    suggestion=suggestion,
                    highlight_joints=highlight_joints,
                )
                self._captured_codes.add(code)
                self.error_events.append(evt)
                new_event = evt
            self.phase = "UNSTABLE"
        else:
            self.valid_hold_sec += dt
            self.phase = "HOLDING"

        self._seg_angles.append(body_line)
        self._seg_total_frames += 1
        if is_frame_valid:
            self._seg_valid_frames += 1

        # 按每 2.5 秒切为一个稳定评估分段，复用前端逐段得分柱状图直观呈现疲劳曲线
        seg_idx = int(self.total_hold_sec // 2.5)
        if seg_idx > self._last_seg_idx:
            self._last_seg_idx = seg_idx
            self._flush_segment(seg_idx)

        return FrameEvaluation(
            primary_angle=body_line,
            secondary_angle=elbow_angle,
            phase=self.phase,
            rep_count=self.total_reps,
            valid_reps=self.valid_reps,
            active_errors=active_errors,
            highlight_joints=highlight_joints,
            new_error_event=new_event,
            hud_hint=hint,
        )

    def finalize(self) -> None:
        """视频结束时结算最后一个未满 2.5 秒的分段。"""
        if self._seg_total_frames >= 5:
            self._flush_segment(self._last_seg_idx + 1)

    def overall_dtw_score(self) -> float:
        if self.total_hold_sec <= 0.1:
            return 0.0
        ratio = self.valid_hold_sec / max(self.total_hold_sec, 0.1)
        return round(max(30.0, min(100.0, ratio * 92.0 + 8.0 * (1.0 if len(self.error_events) == 0 else 0.35))), 1)
