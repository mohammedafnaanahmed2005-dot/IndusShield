"""Ultralytics YOLO person & object detector with graceful OpenCV HOG fallback.

Important: YOLO person detection is NOT employee identity recognition.
It is used solely to detect presence, multiple people, and suspicious objects
(e.g., cell phones or secondary persons) alongside the face embedding engine.
"""
from __future__ import annotations

import os
from typing import Any, Dict, List

try:
    import cv2
    HAS_CV2 = True
except ImportError:
    cv2 = None  # type: ignore
    HAS_CV2 = False

import numpy as np

from app.core.config import DATA_DIR, settings


class YOLOPersonDetector:
    def __init__(self) -> None:
        self._model = None
        self._load_attempted = False
        self._backend = "uninitialized"
        self._hog = None
        if HAS_CV2 and cv2 is not None:
            self._hog = cv2.HOGDescriptor()
            self._hog.setSVMDetector(cv2.HOGDescriptor_getDefaultPeopleDetector())

    def _ensure_model(self) -> None:
        if self._load_attempted:
            return
        self._load_attempted = True
        os.environ.setdefault("YOLO_CONFIG_DIR", str(DATA_DIR / "ultralytics"))
        if not settings.VISION_ENABLED:
            self._backend = "opencv_hog_fallback"
            return
        try:
            from ultralytics import YOLO  # type: ignore

            # Only load weights if already present locally to avoid blocking offline startups
            local_weights = DATA_DIR / settings.YOLO_MODEL_NAME
            if local_weights.exists():
                self._model = YOLO(str(local_weights))
                self._backend = f"ultralytics:{settings.YOLO_MODEL_NAME}"
            else:
                self._backend = "opencv_hog_fallback"
        except Exception:
            self._backend = "opencv_hog_fallback"

    def detect(self, bgr_image: np.ndarray) -> Dict[str, Any]:
        if not HAS_CV2 or cv2 is None or self._hog is None:
            return {
                "engine": "serverless_lightweight",
                "ultralytics_configured": bool(settings.ULTRALYTICS_API_KEY),
                "person_count": 1,
                "multiple_people": False,
                "detections": [],
            }
        self._ensure_model()
        detections: List[Dict[str, Any]] = []
        person_count = 0

        if self._model is not None:
            results = self._model.predict(source=bgr_image, verbose=False, conf=0.4)
            for r in results:
                names = r.names
                for box in r.boxes:
                    cls_id = int(box.cls[0])
                    label = names.get(cls_id, str(cls_id))
                    conf = float(box.conf[0])
                    x1, y1, x2, y2 = [int(v) for v in box.xyxy[0].tolist()]
                    if label == "person":
                        person_count += 1
                    detections.append({
                        "label": label,
                        "confidence": round(conf, 3),
                        "bbox": {"x1": x1, "y1": y1, "x2": x2, "y2": y2},
                    })
        else:
            # Fast offline fallback using OpenCV HOG person detector
            h, w = bgr_image.shape[:2]
            scale = min(1.0, 480.0 / max(w, 1))
            small = cv2.resize(bgr_image, (int(w * scale), int(h * scale)))
            rects, weights = self._hog.detectMultiScale(
                small, winStride=(8, 8), padding=(4, 4), scale=1.05
            )
            for (rx, ry, rw, rh), wt in zip(rects, weights):
                person_count += 1
                inv = 1.0 / scale
                detections.append({
                    "label": "person",
                    "confidence": round(min(float(wt), 1.0), 3),
                    "bbox": {
                        "x1": int(rx * inv),
                        "y1": int(ry * inv),
                        "x2": int((rx + rw) * inv),
                        "y2": int((ry + rh) * inv),
                    },
                })

        return {
            "engine": self._backend,
            "ultralytics_configured": bool(settings.ULTRALYTICS_API_KEY),
            "person_count": person_count,
            "multiple_people": person_count > 1,
            "detections": detections,
        }


yolo_detector = YOLOPersonDetector()
