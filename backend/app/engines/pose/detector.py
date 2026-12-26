from pathlib import Path
import threading
from typing import Dict, Optional, Tuple
import cv2
import numpy as np

from app.core.config import DATA_DIR

LandmarkMap = Dict[str, Tuple[float, float, float]]

# COCO-17 关键点索引映射 (YOLOv8-Pose / KeypointRCNN 通用)
COCO_KEYPOINT_NAMES = [
    "nose",
    "left_eye",
    "right_eye",
    "left_ear",
    "right_ear",
    "left_shoulder",
    "right_shoulder",
    "left_elbow",
    "right_elbow",
    "left_wrist",
    "right_wrist",
    "left_hip",
    "right_hip",
    "left_knee",
    "right_knee",
    "left_ankle",
    "right_ankle",
]

# MediaPipe-33 关键点索引映射
MP_LANDMARK_INDEX = {
    "nose": 0,
    "left_shoulder": 11,
    "right_shoulder": 12,
    "left_elbow": 13,
    "right_elbow": 14,
    "left_wrist": 15,
    "right_wrist": 16,
    "left_hip": 23,
    "right_hip": 24,
    "left_knee": 25,
    "right_knee": 26,
    "left_ankle": 27,
    "right_ankle": 28,
}

NEEDED_JOINTS = set(MP_LANDMARK_INDEX.keys())


class PoseDetector:
    """
    统一人体骨骼关键点检测器（线程安全、非阻塞预热）：
    1. 优先 YOLOv8n-Pose（仅 6.5MB，CUDA GPU 单帧 <10ms，CPU 亦可流畅运行）
    2. 次选 MediaPipe Pose（若安装了 solutions API）
    3. 兜底 PyTorch KeypointRCNN
    """

    def __init__(self) -> None:
        self.backend_name: str = "initializing"
        self.is_ready: bool = False
        self._lock = threading.Lock()
        self._yolo_model = None
        self._yolo_device = "cpu"
        self._mp_pose = None
        self._torch_model = None
        self._torch_device = "cpu"

    def ensure_ready(self) -> None:
        if self.is_ready:
            return
        with self._lock:
            if self.is_ready:
                return
            # 1. 优先尝试 YOLOv8n-Pose
            try:
                import torch
                from ultralytics import YOLO

                weight_path = DATA_DIR / "yolov8n-pose.pt"
                model_ref = str(weight_path) if weight_path.exists() else str(weight_path)
                model = YOLO(model_ref)
                device = "cuda" if torch.cuda.is_available() else "cpu"
                # 单帧预热，消除首次推理冷启动延迟
                dummy = np.zeros((320, 320, 3), dtype=np.uint8)
                model.predict(dummy, device=device, imgsz=320, verbose=False)
                self._yolo_model = model
                self._yolo_device = device
                self.backend_name = f"yolov8n_pose_{device}"
                self.is_ready = True
                return
            except Exception:
                pass

            # 2. 次选 MediaPipe Solutions Pose
            try:
                import mediapipe as mp

                if hasattr(mp, "solutions") and hasattr(mp.solutions, "pose"):
                    self._mp_pose = mp.solutions.pose.Pose(
                        static_image_mode=False,
                        model_complexity=1,
                        smooth_landmarks=False,
                        min_detection_confidence=0.5,
                        min_tracking_confidence=0.5,
                    )
                    self.backend_name = "mediapipe_pose"
                    self.is_ready = True
                    return
            except Exception:
                pass

            # 3. 兜底 PyTorch KeypointRCNN
            import torch
            import torchvision
            from torchvision.models.detection import KeypointRCNN_ResNet50_FPN_Weights

            self._torch_device = "cuda" if torch.cuda.is_available() else "cpu"
            weights = KeypointRCNN_ResNet50_FPN_Weights.DEFAULT
            model = torchvision.models.detection.keypointrcnn_resnet50_fpn(
                weights=weights
            )
            model.to(self._torch_device)
            model.eval()
            self._torch_model = model
            self.backend_name = f"keypointrcnn_{self._torch_device}"
            self.is_ready = True

    def detect(self, frame_bgr: np.ndarray) -> Optional[LandmarkMap]:
        h, w = frame_bgr.shape[:2]
        if h == 0 or w == 0:
            return None

        self.ensure_ready()

        # YOLOv8n-Pose 推理路径
        if self._yolo_model is not None:
            results = self._yolo_model.predict(
                frame_bgr,
                device=self._yolo_device,
                imgsz=480,
                conf=0.35,
                verbose=False,
            )
            if not results or results[0].keypoints is None:
                return None
            kp_data = results[0].keypoints.data  # (N, 17, 3) -> x, y, conf
            if kp_data is None or kp_data.shape[0] == 0:
                return None
            # 若画面中多人，优先取检测框面积最大（最靠前景）的人体
            best_idx = 0
            if results[0].boxes is not None and len(results[0].boxes.xywh) > 1:
                areas = (
                    results[0].boxes.xywh[:, 2] * results[0].boxes.xywh[:, 3]
                ).detach().cpu().numpy()
                best_idx = int(np.argmax(areas))

            pts = kp_data[best_idx].detach().cpu().numpy()
            out: LandmarkMap = {}
            for idx, name in enumerate(COCO_KEYPOINT_NAMES):
                if name in NEEDED_JOINTS:
                    x, y, conf = pts[idx]
                    out[name] = (float(x / w), float(y / h), float(conf))
            return out

        # MediaPipe 推理路径
        if self._mp_pose is not None:
            rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
            res = self._mp_pose.process(rgb)
            if not res.pose_landmarks:
                return None
            lm_list = res.pose_landmarks.landmark
            out = {}
            for name, idx in MP_LANDMARK_INDEX.items():
                pt = lm_list[idx]
                out[name] = (float(pt.x), float(pt.y), float(pt.visibility))
            return out

        # KeypointRCNN 兜底路径
        import torch

        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        max_dim = max(h, w)
        if max_dim > 640:
            scale = 640.0 / max_dim
            rgb_small = cv2.resize(rgb, (int(w * scale), int(h * scale)))
        else:
            rgb_small = rgb
        sh, sw = rgb_small.shape[:2]

        tensor = (
            torch.from_numpy(rgb_small)
            .permute(2, 0, 1)
            .float()
            .div(255.0)
            .to(self._torch_device)
        )
        with torch.no_grad():
            outputs = self._torch_model([tensor])[0]

        scores = outputs["scores"].detach().cpu().numpy()
        if len(scores) == 0 or scores[0] < 0.6:
            return None

        keypoints = outputs["keypoints"][0].detach().cpu().numpy()
        kp_scores = outputs["keypoints_scores"][0].detach().cpu().numpy()
        out = {}
        for idx, name in enumerate(COCO_KEYPOINT_NAMES):
            if name in NEEDED_JOINTS:
                x, y, _ = keypoints[idx]
                conf = float(1.0 / (1.0 + np.exp(-kp_scores[idx] / 3.0)))
                out[name] = (float(x / sw), float(y / sh), conf)
        return out


_DETECTOR_SINGLETON: Optional[PoseDetector] = None


def get_pose_detector() -> PoseDetector:
    global _DETECTOR_SINGLETON
    if _DETECTOR_SINGLETON is None:
        _DETECTOR_SINGLETON = PoseDetector()
    return _DETECTOR_SINGLETON


def warmup_pose_detector_async() -> None:
    """应用启动时在后台守护线程异步预热姿态模型，不阻塞接口启动与响应。"""
    det = get_pose_detector()
    threading.Thread(target=det.ensure_ready, daemon=True).start()
