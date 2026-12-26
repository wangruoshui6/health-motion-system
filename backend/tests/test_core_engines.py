"""核心算法纯 CPU 单元测试（不依赖 torch / ultralytics / onnxruntime，用于 CI 快速回归验证）。"""
from datetime import date, timedelta
from pathlib import Path
import sys
import unittest
import numpy as np

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app.engines.pose.smoothing import KalmanFilter1D, MovingAverageFilter1D, OneEuroFilter1D  # noqa: E402
from app.engines.pose.geometry import calc_angle, calc_vertical_inclination  # noqa: E402
from app.engines.pose.dtw_scorer import compute_dtw_distance, score_rep_by_dtw  # noqa: E402
from app.engines.pose.analyzers import create_analyzer  # noqa: E402
from app.engines.pose.classifier import get_exercise_classifier  # noqa: E402
from app.engines.pose.demo_simulator import _build_exercise_landmarks  # noqa: E402
from app.engines.physiology.gpx_parser import generate_sample_gpx_bytes, parse_gpx_content  # noqa: E402
from app.engines.physiology.training_load import (  # noqa: E402
    calc_aerobic_decoupling,
    calc_banister_trimp,
    calc_karvonen_zones,
    compute_atl_ctl_tsb_series,
)
from app.engines.physiology.metabolism import compute_body_metrics  # noqa: E402
from app.engines.physiology.anomaly_detector import detect_health_anomalies  # noqa: E402


class TestCoreEngines(unittest.TestCase):
    def test_geometry_angles(self):
        self.assertAlmostEqual(calc_angle((0, 1), (0, 0), (1, 0)), 90.0, places=3)
        self.assertAlmostEqual(calc_angle((-1, 0), (0, 0), (1, 0)), 180.0, places=3)
        self.assertAlmostEqual(calc_vertical_inclination((0.5, 0.2), (0.5, 0.6)), 0.0, places=3)

    def test_filters_and_lag_free_one_euro(self):
        rng = np.random.default_rng(7)
        ts = [i / 25.0 for i in range(100)]
        clean = [120.0 + 40.0 * np.sin(2 * np.pi * t / 2.2) for t in ts]
        noisy = [v + float(rng.normal(0.0, 3.5)) for v in clean]
        oe = OneEuroFilter1D(min_cutoff=1.8, beta=0.05)
        ma = MovingAverageFilter1D(window=5)
        kf = KalmanFilter1D(process_var=0.4, meas_var=9.0)
        out_oe = [oe.filter(v, t) for v, t in zip(noisy, ts)]
        out_ma = [ma.filter(v, t) for v, t in zip(noisy, ts)]
        out_kf = [kf.filter(v, t) for v, t in zip(noisy, ts)]
        rmse_oe = float(np.sqrt(np.mean((np.array(out_oe) - np.array(clean)) ** 2)))
        rmse_raw = float(np.sqrt(np.mean((np.array(noisy) - np.array(clean)) ** 2)))
        self.assertLess(rmse_oe, rmse_raw)
        self.assertEqual(len(out_ma), 100)
        self.assertEqual(len(out_kf), 100)

    def test_dtw_scoring(self):
        seq = [172, 160, 140, 110, 82, 80, 100, 130, 160, 172]
        self.assertEqual(compute_dtw_distance(seq, seq), 0.0)
        high = score_rep_by_dtw(seq, "squat", penalty_points=0.0)
        low = score_rep_by_dtw(seq, "squat", penalty_points=20.0)
        self.assertGreater(high, 80.0)
        self.assertLess(low, high)

    def test_five_exercise_analyzers_and_classifier(self):
        clf = get_exercise_classifier()
        for ex in ("squat", "pushup", "curl", "jumping_jack", "plank"):
            analyzer = create_analyzer(ex)
            seq = []
            for i in range(40):
                t = i / 39.0
                lm = _build_exercise_landmarks(ex, t, "good")
                seq.append(lm)
                ev = analyzer.update(lm, i, i * 0.05)
                self.assertGreaterEqual(ev.primary_angle, 0.0)
            if hasattr(analyzer, "finalize"):
                analyzer.finalize()
            pred, probs = clf.predict(seq)
            self.assertEqual(pred, ex, f"Expected {ex}, got {pred} ({probs})")

    def test_gpx_parser_and_physiology_models(self):
        parsed = parse_gpx_content(generate_sample_gpx_bytes())
        self.assertGreater(parsed["distance_km"], 4.0)
        self.assertLess(parsed["simplified_point_count"], parsed["raw_point_count"])

        zones = calc_karvonen_zones(parsed["all_hrs"], resting_hr=59, max_hr=198)
        self.assertEqual(len(zones["zones"]), 5)
        trimp = calc_banister_trimp(1800, 155, 59, 198, gender="male")
        self.assertGreater(trimp, 20.0)
        aerobic = calc_aerobic_decoupling(parsed["points"])
        self.assertIn("decoupling_pct", aerobic)

        series = compute_atl_ctl_tsb_series(
            [{"load_date": date.today() - timedelta(days=i), "daily_trimp": 40.0} for i in range(14)]
        )
        self.assertEqual(len(series), 14)

        body = compute_body_metrics("male", 22, 176.0, 69.2, "moderate", "fat_loss")
        self.assertAlmostEqual(body["bmi"], 22.3, places=1)
        self.assertGreater(body["tdee"], body["bmr"])

    def test_anomaly_detection(self):
        today = date.today()
        records = []
        for i in range(28):
            rhr = 72 if i == 25 else 58
            sleep = 4.6 if i == 25 else 7.5
            trimp = 128.0 if i == 25 else 35.0
            records.append(
                {
                    "metric_date": today - timedelta(days=27 - i),
                    "avg_resting_hr": rhr,
                    "sleep_hours": sleep,
                    "daily_trimp": trimp,
                    "steps": 15000 if i == 25 else 8500,
                }
            )
        alerts = detect_health_anomalies(records)
        self.assertGreaterEqual(len(alerts), 1)
        target_date = today - timedelta(days=2)
        self.assertTrue(any(a["metric_date"] == target_date for a in alerts))


if __name__ == "__main__":
    unittest.main()
