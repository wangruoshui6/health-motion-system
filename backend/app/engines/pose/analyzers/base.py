from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

LandmarkMap = Dict[str, Tuple[float, float, float]]


@dataclass
class DetectedErrorEvent:
    rep_index: int
    timestamp_sec: float
    frame_index: int
    error_code: str
    error_name: str
    measured_value: float
    threshold_value: float
    unit: str
    severity: str  # medium / high
    suggestion: str
    highlight_joints: List[str] = field(default_factory=list)


@dataclass
class FrameEvaluation:
    primary_angle: float
    secondary_angle: float
    phase: str  # READY / DESCENDING / BOTTOM / ASCENDING
    rep_count: int
    valid_reps: int
    active_errors: List[str] = field(default_factory=list)
    highlight_joints: List[str] = field(default_factory=list)
    new_error_event: Optional[DetectedErrorEvent] = None
    hud_hint: str = "姿态标准，保持节奏"


@dataclass
class RepSummary:
    rep_index: int
    is_valid: bool
    dtw_score: float
    min_primary_angle: float
    max_secondary_metric: float
    error_codes: List[str]


class BaseExerciseAnalyzer(ABC):
    """运动动作有限状态机（FSM）基类"""

    exercise_type: str = "squat"
    exercise_label: str = "深蹲"
    primary_label: str = "关节角"
    secondary_label: str = "姿态角"

    def __init__(self) -> None:
        self.phase: str = "READY"
        self.total_reps: int = 0
        self.valid_reps: int = 0
        self.invalid_reps: int = 0
        self.rep_summaries: List[RepSummary] = []
        self.error_events: List[DetectedErrorEvent] = []
        self._current_rep_angles: List[float] = []
        self._current_rep_errors: Dict[str, DetectedErrorEvent] = {}

    @staticmethod
    def _pick_side(lm: LandmarkMap) -> str:
        """自动选择置信度更高的一侧肢体用于侧拍分析。"""
        left_conf = (
            lm.get("left_shoulder", (0, 0, 0))[2]
            + lm.get("left_hip", (0, 0, 0))[2]
            + lm.get("left_knee", (0, 0, 0))[2]
        )
        right_conf = (
            lm.get("right_shoulder", (0, 0, 0))[2]
            + lm.get("right_hip", (0, 0, 0))[2]
            + lm.get("right_knee", (0, 0, 0))[2]
        )
        return "left" if left_conf >= right_conf else "right"

    @abstractmethod
    def compute_metrics(self, lm: LandmarkMap) -> Tuple[float, float, str]:
        """返回 (primary_angle, secondary_metric, active_side)"""

    @abstractmethod
    def update(
        self, lm: LandmarkMap, frame_index: int, timestamp_sec: float
    ) -> FrameEvaluation:
        """每帧状态机更新并返回实时评估结果"""

    def overall_dtw_score(self) -> float:
        if not self.rep_summaries:
            return 0.0
        return round(
            sum(r.dtw_score for r in self.rep_summaries) / len(self.rep_summaries), 1
        )
