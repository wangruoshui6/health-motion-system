import math
from typing import Dict, List, Tuple


class OneEuroFilter1D:
    """
    One-Euro Filter (Casiez et al., CHI 2012)
    自适应低通滤波器：静态/慢速时强平滑消除骨骼关键点抖动，快速运动时提高截止频率降低滞后。
    """

    def __init__(
        self,
        min_cutoff: float = 1.2,
        beta: float = 0.02,
        d_cutoff: float = 1.0,
    ):
        self.min_cutoff = min_cutoff
        self.beta = beta
        self.d_cutoff = d_cutoff
        self._x_prev: float | None = None
        self._dx_prev: float = 0.0
        self._t_prev: float | None = None

    @staticmethod
    def _alpha(cutoff: float, dt: float) -> float:
        tau = 1.0 / (2.0 * math.pi * max(cutoff, 1e-5))
        return 1.0 / (1.0 + tau / max(dt, 1e-5))

    def filter(self, x: float, t: float) -> float:
        if self._x_prev is None or self._t_prev is None:
            self._x_prev = x
            self._t_prev = t
            self._dx_prev = 0.0
            return x

        dt = max(t - self._t_prev, 1e-4)
        dx = (x - self._x_prev) / dt
        a_d = self._alpha(self.d_cutoff, dt)
        dx_hat = a_d * dx + (1.0 - a_d) * self._dx_prev

        cutoff = self.min_cutoff + self.beta * abs(dx_hat)
        a = self._alpha(cutoff, dt)
        x_hat = a * x + (1.0 - a) * self._x_prev

        self._x_prev = x_hat
        self._dx_prev = dx_hat
        self._t_prev = t
        return x_hat


class MovingAverageFilter1D:
    """固定窗口滑动均值滤波器（用于论文对比实验基准组）。"""

    def __init__(self, window: int = 5):
        self.window = window
        self._buf: List[float] = []

    def filter(self, x: float, _t: float = 0.0) -> float:
        self._buf.append(x)
        if len(self._buf) > self.window:
            self._buf.pop(0)
        return sum(self._buf) / len(self._buf)


class KalmanFilter1D:
    """一维常速度近似卡尔曼滤波器（用于论文横向平滑度与相位滞后对比实验）。"""

    def __init__(self, process_var: float = 0.0005, meas_var: float = 0.008):
        self.q = process_var
        self.r = meas_var
        self._x: float | None = None
        self._p: float = 1.0

    def filter(self, z: float, _t: float = 0.0) -> float:
        if self._x is None:
            self._x = z
            return z
        p_pred = self._p + self.q
        k = p_pred / (p_pred + self.r)
        self._x = self._x + k * (z - self._x)
        self._p = (1.0 - k) * p_pred
        return self._x


class PoseLandmarkSmoother:
    """对全部命名骨骼关键点进行二维 One-Euro 滤波，并统计去噪前后高阶抖动降低比例。"""

    def __init__(self, min_cutoff: float = 1.4, beta: float = 0.03):
        self.min_cutoff = min_cutoff
        self.beta = beta
        self._filters: Dict[str, Tuple[OneEuroFilter1D, OneEuroFilter1D]] = {}
        self._raw_angle_history: List[float] = []
        self._smooth_angle_history: List[float] = []

    def smooth(
        self, landmarks: Dict[str, Tuple[float, float, float]], timestamp: float
    ) -> Dict[str, Tuple[float, float, float]]:
        smoothed: Dict[str, Tuple[float, float, float]] = {}
        for name, (x, y, conf) in landmarks.items():
            if name not in self._filters:
                self._filters[name] = (
                    OneEuroFilter1D(self.min_cutoff, self.beta),
                    OneEuroFilter1D(self.min_cutoff, self.beta),
                )
            fx, fy = self._filters[name]
            smoothed[name] = (fx.filter(x, timestamp), fy.filter(y, timestamp), conf)
        return smoothed

    def record_angle_pair(self, raw_angle: float, smooth_angle: float) -> None:
        self._raw_angle_history.append(raw_angle)
        self._smooth_angle_history.append(smooth_angle)

    def jitter_reduction_percent(self) -> float:
        """基于二阶差分（加速度抖动能量）量化去抖提升幅度，用于论文对比实验。"""
        if len(self._raw_angle_history) < 6:
            return 0.0

        def _second_diff_energy(seq: List[float]) -> float:
            diffs = [
                abs(seq[i + 1] - 2.0 * seq[i] + seq[i - 1])
                for i in range(1, len(seq) - 1)
            ]
            return sum(d * d for d in diffs) / max(len(diffs), 1)

        raw_e = _second_diff_energy(self._raw_angle_history)
        smooth_e = _second_diff_energy(self._smooth_angle_history)
        if raw_e < 1e-6:
            return 0.0
        reduction = max(0.0, min(95.0, (1.0 - smooth_e / raw_e) * 100.0))
        return round(reduction, 1)
