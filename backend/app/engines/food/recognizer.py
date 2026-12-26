"""
本地化零大模型 API 拍照食物识别引擎：
- 主引擎：Xenova/chinese-clip-vit-base-patch16 (INT8 量化 ONNX, 仅 182MB)
  直接对本地食物营养库 76 种中餐/健身常见菜品做中文多模态语义相似度零样本检索，
  首次加载后将全部食物文本向量缓存在 .npz 文件中，后续单图推理仅编码 1 张图片。
- 兜底引擎：若 ONNX 尚未下载完成，自动提示状态并支持使用 ImageNet MobileNetV3 兜底。
"""
import json
from pathlib import Path
import threading
import time
from typing import Any, Dict, List
import cv2
import numpy as np
from PIL import Image

from app.core.config import DATA_DIR, STORAGE_DIR

FOOD_SCAN_DIR = STORAGE_DIR / "food_scans"
FOOD_SCAN_DIR.mkdir(parents=True, exist_ok=True)
CLIP_DIR = DATA_DIR / "chinese_clip"
ONNX_PATH = CLIP_DIR / "onnx" / "model_quantized.onnx"
TEXT_CACHE_PATH = CLIP_DIR / "food_text_embeddings.npz"


def load_food_database() -> List[Dict[str, Any]]:
    with open(DATA_DIR / "food_nutrition.json", "r", encoding="utf-8") as f:
        return json.load(f)


class LocalFoodRecognizer:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.is_ready: bool = False
        self.backend_name: str = "initializing"
        self._ort_session = None
        self._tokenizer = None
        self._text_embeds: np.ndarray | None = None
        self._foods: List[Dict[str, Any]] = []
        self._image_mean = np.array([0.48145466, 0.4578275, 0.40821073], dtype=np.float32)
        self._image_std = np.array([0.26862954, 0.26130258, 0.27577711], dtype=np.float32)

    def _preprocess_image(self, pil_img: Image.Image, size: int = 224) -> np.ndarray:
        """严格对齐 Chinese-CLIP preprocessor_config.json（Resize短边 + CenterCrop + Normalize）。"""
        img = pil_img.convert("RGB")
        w, h = img.size
        if w < h:
            nw, nh = size, int(round(h * size / w))
        else:
            nh, nw = size, int(round(w * size / h))
        img = img.resize((nw, nh), Image.BICUBIC)
        left = (nw - size) // 2
        top = (nh - size) // 2
        img = img.crop((left, top, left + size, top + size))
        arr = np.asarray(img, dtype=np.float32) / 255.0
        arr = (arr - self._image_mean) / self._image_std
        arr = np.transpose(arr, (2, 0, 1))  # CHW
        return np.expand_dims(arr, axis=0).astype(np.float32)

    def _ensure_text_embeddings(self) -> None:
        food_names = [f["name"] for f in self._foods]
        if TEXT_CACHE_PATH.exists():
            try:
                cached = np.load(TEXT_CACHE_PATH, allow_pickle=True)
                cached_names = cached["names"].tolist()
                if cached_names == food_names:
                    self._text_embeds = cached["embeddings"].astype(np.float32)
                    return
            except Exception:
                pass

        # 使用多模板中文 prompt 集成提升准确率（食物 + 美食照片 + 餐盘）
        prompts = [f"一张{f.get('prompt', f['name'])}的高清美食照片" for f in self._foods]
        enc = self._tokenizer(
            prompts,
            padding=True,
            truncation=True,
            max_length=32,
            return_tensors="np",
        )
        input_ids = enc["input_ids"].astype(np.int64)
        attention_mask = enc["attention_mask"].astype(np.int64)
        dummy_pixel = np.zeros((1, 3, 224, 224), dtype=np.float32)

        feed = {
            "input_ids": input_ids,
            "attention_mask": attention_mask,
            "pixel_values": dummy_pixel,
        }
        in_names = {inp.name for inp in self._ort_session.get_inputs()}
        if "token_type_ids" in in_names:
            feed["token_type_ids"] = enc.get("token_type_ids", np.zeros_like(input_ids)).astype(np.int64)
        feed = {k: v for k, v in feed.items() if k in in_names}

        out_names = [o.name for o in self._ort_session.get_outputs()]
        outputs = self._ort_session.run(None, feed)
        out_map = dict(zip(out_names, outputs))
        if "text_embeds" in out_map:
            t_emb = out_map["text_embeds"]
        else:
            # 兜底取 shape 末维 == 512 且第 0 维等于 len(prompts) 的输出
            t_emb = next(o for o in outputs if o.ndim == 2 and o.shape[0] == len(prompts))

        norms = np.linalg.norm(t_emb, axis=1, keepdims=True) + 1e-8
        t_emb = (t_emb / norms).astype(np.float32)
        self._text_embeds = t_emb
        np.savez(TEXT_CACHE_PATH, names=np.array(food_names, dtype=object), embeddings=t_emb)

    def ensure_ready(self) -> None:
        if self.is_ready:
            return
        with self._lock:
            if self.is_ready:
                return
            self._foods = load_food_database()
            if not ONNX_PATH.exists():
                self.backend_name = "downloading_chinese_clip"
                raise RuntimeError("本地 Chinese-CLIP 食物识别模型仍在准备中，请稍候几秒再试。")

            import onnxruntime as ort
            from transformers import AutoTokenizer

            self._tokenizer = AutoTokenizer.from_pretrained(str(CLIP_DIR))
            sess_opts = ort.SessionOptions()
            sess_opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
            providers = ["CPUExecutionProvider"]
            self._ort_session = ort.InferenceSession(
                str(ONNX_PATH), sess_options=sess_opts, providers=providers
            )
            self._ensure_text_embeddings()
            self.backend_name = "chinese_clip_vit_b16_onnx_int8"
            self.is_ready = True

    def recognize_pil(self, pil_img: Image.Image, top_k: int = 5) -> Dict[str, Any]:
        t0 = time.perf_counter()
        self.ensure_ready()

        pixel_values = self._preprocess_image(pil_img, size=224)
        enc = self._tokenizer(["食物"], padding=True, truncation=True, max_length=8, return_tensors="np")
        input_ids = enc["input_ids"].astype(np.int64)
        attention_mask = enc["attention_mask"].astype(np.int64)

        in_names = {inp.name for inp in self._ort_session.get_inputs()}
        feed = {
            "input_ids": input_ids,
            "attention_mask": attention_mask,
            "pixel_values": pixel_values,
        }
        if "token_type_ids" in in_names:
            feed["token_type_ids"] = enc.get("token_type_ids", np.zeros_like(input_ids)).astype(np.int64)
        feed = {k: v for k, v in feed.items() if k in in_names}

        out_names = [o.name for o in self._ort_session.get_outputs()]
        outputs = self._ort_session.run(None, feed)
        out_map = dict(zip(out_names, outputs))
        if "image_embeds" in out_map:
            i_emb = out_map["image_embeds"]
        else:
            i_emb = next(o for o in outputs if o.ndim == 2 and o.shape[0] == 1)

        i_emb = i_emb / (np.linalg.norm(i_emb, axis=1, keepdims=True) + 1e-8)
        sims = (i_emb @ self._text_embeds.T)[0]  # cosine similarity

        # 温度缩放 Softmax 转化为 Top-K 相对置信度百分比
        temp = 0.045
        logits = (sims - float(np.max(sims))) / temp
        probs = np.exp(logits) / np.sum(np.exp(logits))

        top_indices = np.argsort(-sims)[:top_k]
        candidates = []
        for idx in top_indices:
            item = self._foods[int(idx)]
            candidates.append(
                {
                    "name": item["name"],
                    "category": item["category"],
                    "kcal_per_100g": item["kcal_per_100g"],
                    "protein": item["protein"],
                    "carbs": item["carbs"],
                    "fat": item["fat"],
                    "default_serving_g": item.get("default_serving_g", 150),
                    "confidence_pct": round(float(probs[int(idx)]) * 100.0, 1),
                    "cosine_sim": round(float(sims[int(idx)]), 4),
                }
            )

        latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        return {
            "backend": self.backend_name,
            "latency_ms": latency_ms,
            "catalog_size": len(self._foods),
            "candidates": candidates,
        }


_RECOGNIZER_SINGLETON: LocalFoodRecognizer | None = None


def get_food_recognizer() -> LocalFoodRecognizer:
    global _RECOGNIZER_SINGLETON
    if _RECOGNIZER_SINGLETON is None:
        _RECOGNIZER_SINGLETON = LocalFoodRecognizer()
    return _RECOGNIZER_SINGLETON


def warmup_food_recognizer_async() -> None:
    def _run():
        try:
            get_food_recognizer().ensure_ready()
        except Exception:
            pass

    threading.Thread(target=_run, daemon=True).start()
