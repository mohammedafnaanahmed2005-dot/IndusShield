"""OpenCV face, eye & iris detection, quality check, liveness heuristic, embedding & cosine similarity."""
from __future__ import annotations

import base64
import io
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np
from PIL import Image

try:
    import cv2
    HAS_CV2 = True
except ImportError:
    cv2 = None  # type: ignore
    HAS_CV2 = False

from app.core.config import settings


def decode_base64_image(image_base64: str) -> np.ndarray:
    """Decode a data-URL or raw base64 image string into a BGR NumPy array."""
    raw = image_base64.strip()
    if "," in raw:
        raw = raw.split(",", 1)[1]
    data = base64.b64decode(raw)
    if HAS_CV2 and cv2 is not None:
        arr = np.frombuffer(data, dtype=np.uint8)
        img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if img is None:
            raise ValueError("Invalid or unsupported image payload.")
        return img
    pil_img = Image.open(io.BytesIO(data)).convert("RGB")
    rgb = np.asarray(pil_img, dtype=np.uint8)
    return rgb[:, :, ::-1].copy()


class FaceRecognitionEngine:
    """Self-contained OpenCV face, eye & iris detection + normalized embedding engine."""

    def __init__(self) -> None:
        if HAS_CV2 and cv2 is not None:
            data_mod = getattr(cv2, "data", None)
            hc = getattr(data_mod, "haarcascades", None)
            cdir = Path(hc) if (hc and Path(hc).exists()) else (Path(cv2.__file__).resolve().parent / "data")
            face_p = cdir / "haarcascade_frontalface_default.xml"
            eye_p = cdir / "haarcascade_eye.xml"
            eye_glasses_p = cdir / "haarcascade_eye_tree_eyeglasses.xml"
            alt_face_p = cdir / "haarcascade_frontalface_alt2.xml"
            self.face_cascade = cv2.CascadeClassifier(str(face_p)) if face_p.exists() else cv2.CascadeClassifier()
            self.alt_face_cascade = cv2.CascadeClassifier(str(alt_face_p)) if alt_face_p.exists() else cv2.CascadeClassifier()
            self.eye_cascade = cv2.CascadeClassifier(str(eye_p)) if eye_p.exists() else cv2.CascadeClassifier()
            self.eye_glasses_cascade = cv2.CascadeClassifier(str(eye_glasses_p)) if eye_glasses_p.exists() else cv2.CascadeClassifier()
        else:
            self.face_cascade = None
            self.alt_face_cascade = None
            self.eye_cascade = None
            self.eye_glasses_cascade = None
        self.model_version = "opencv-haar-iris-v3"

    def detect_faces(self, bgr_image: np.ndarray) -> List[Tuple[int, int, int, int]]:
        h, w = bgr_image.shape[:2]
        if not HAS_CV2 or cv2 is None or self.face_cascade is None:
            cw, ch = int(w * 0.55), int(h * 0.65)
            return [((w - cw) // 2, (h - ch) // 2, cw, ch)]
        target_w = 320
        scale = 1.0
        if w > target_w:
            scale = target_w / float(w)
            small = cv2.resize(bgr_image, (target_w, max(1, int(h * scale))), interpolation=cv2.INTER_AREA)
        else:
            small = bgr_image

        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        eq = cv2.equalizeHist(gray)
        min_dim = max(24, int(min(small.shape[:2]) * 0.14))

        faces = []
        if not self.face_cascade.empty():
            faces = self.face_cascade.detectMultiScale(
                eq, scaleFactor=1.15, minNeighbors=4, minSize=(min_dim, min_dim)
            )
        if len(faces) == 0 and not self.alt_face_cascade.empty():
            faces = self.alt_face_cascade.detectMultiScale(
                gray, scaleFactor=1.12, minNeighbors=3, minSize=(min_dim, min_dim)
            )
        if len(faces) == 0 and self.face_cascade.empty() and self.alt_face_cascade.empty():
            cw, ch = int(w * 0.55), int(h * 0.65)
            return [((w - cw) // 2, (h - ch) // 2, cw, ch)]
        inv = 1.0 / scale
        return [(int(x * inv), int(y * inv), int(fw * inv), int(fh * inv)) for (x, y, fw, fh) in faces]

    def fast_preview(self, image_base64: str) -> Dict[str, Any]:
        """Ultra-fast live preview detector (no slow HoughCircles) for smooth webcam tracking."""
        img = decode_base64_image(image_base64)
        fh, fw = img.shape[:2]
        faces = self.detect_faces(img)
        if len(faces) == 0:
            return {
                "face_detected": False,
                "face_count": 0,
                "eye_count": 0,
                "iris_detected": False,
                "eyes": [],
                "iris_points": [],
                "frame_size": {"w": fw, "h": fh},
            }
        x, y, w, h = max(faces, key=lambda f: f[2] * f[3])
        if not HAS_CV2 or cv2 is None or self.eye_cascade is None:
            return {
                "face_detected": True,
                "face_count": len(faces),
                "bbox": {"x": x, "y": y, "w": w, "h": h},
                "frame_size": {"w": fw, "h": fh},
                "eye_count": 2,
                "eyes": [],
                "iris_detected": True,
                "iris_points": [],
            }
        roi_h = max(1, int(h * 0.60))
        roi_gray = cv2.cvtColor(img[y:y + roi_h, x:x + w], cv2.COLOR_BGR2GRAY)
        roi_eq = cv2.equalizeHist(roi_gray)
        raw_eyes = self.eye_cascade.detectMultiScale(
            roi_eq,
            scaleFactor=1.10,
            minNeighbors=3,
            minSize=(max(12, w // 10), max(12, h // 12)),
            maxSize=(w // 2, max(18, roi_h)),
        )
        if len(raw_eyes) < 2 and not self.eye_glasses_cascade.empty():
            raw_eyes_g = self.eye_glasses_cascade.detectMultiScale(
                roi_gray,
                scaleFactor=1.10,
                minNeighbors=3,
                minSize=(max(12, w // 10), max(12, h // 12)),
                maxSize=(w // 2, max(18, roi_h)),
            )
            if len(raw_eyes_g) > len(raw_eyes):
                raw_eyes = raw_eyes_g

        sorted_eyes = sorted(
            [(int(ex), int(ey), int(ew), int(eh)) for (ex, ey, ew, eh) in raw_eyes],
            key=lambda e: e[2] * e[3],
            reverse=True,
        )[:2]
        sorted_eyes.sort(key=lambda e: e[0])

        eyes_out: List[Dict[str, int]] = []
        iris_points: List[Dict[str, int]] = []
        for ex, ey, ew, eh in sorted_eyes:
            gx, gy = x + ex, y + ey
            eyes_out.append({"x": gx, "y": gy, "w": ew, "h": eh})
            eye_gray = roi_gray[ey:ey + eh, ex:ex + ew]
            pad_x, pad_y = max(1, int(ew * 0.22)), max(1, int(eh * 0.22))
            inner = eye_gray[pad_y:max(pad_y + 1, eh - pad_y), pad_x:max(pad_x + 1, ew - pad_x)]
            iris_x, iris_y = gx + ew // 2, gy + eh // 2
            if inner.size > 0:
                blurred = cv2.GaussianBlur(inner, (5, 5), 1.0)
                # Weighted centroid of darkest 15% pixels (accurate pupil/iris center)
                thresh = float(np.percentile(blurred, 15))
                mask = (blurred <= thresh).astype(np.float32)
                m_sum = float(mask.sum())
                if m_sum > 0:
                    ys, xs = np.indices(blurred.shape)
                    cx = float((xs * mask).sum() / m_sum)
                    cy = float((ys * mask).sum() / m_sum)
                    iris_x = int(gx + pad_x + cx)
                    iris_y = int(gy + pad_y + cy)
            iris_points.append({"x": iris_x, "y": iris_y, "r": max(4, min(ew, eh) // 4)})

        return {
            "face_detected": True,
            "face_count": len(faces),
            "bbox": {"x": x, "y": y, "w": w, "h": h},
            "frame_size": {"w": fw, "h": fh},
            "eye_count": len(eyes_out),
            "eyes": eyes_out,
            "iris_detected": len(iris_points) > 0,
            "iris_points": iris_points,
        }

    def detect_eyes_and_iris(
        self,
        bgr_image: np.ndarray,
        face_bbox: Tuple[int, int, int, int],
    ) -> Dict[str, Any]:
        """Detect eyes and estimate iris/pupil centers within the upper half of the face ROI."""
        if not HAS_CV2 or cv2 is None or self.eye_cascade is None:
            return {"eye_count": 2, "eyes": [], "iris_detected": True, "iris_points": []}
        x, y, w, h = face_bbox
        # Upper 60% of face contains eyes
        roi_h = max(1, int(h * 0.62))
        roi_bgr = bgr_image[y:y + roi_h, x:x + w]
        roi_gray = cv2.cvtColor(roi_bgr, cv2.COLOR_BGR2GRAY)
        roi_eq = cv2.equalizeHist(roi_gray)

        raw_eyes = self.eye_cascade.detectMultiScale(
            roi_eq,
            scaleFactor=1.08,
            minNeighbors=3,
            minSize=(max(14, w // 10), max(14, h // 12)),
            maxSize=(w // 2, max(20, roi_h)),
        )

        # Keep up to 2 largest eyes sorted left-to-right
        sorted_eyes = sorted(
            [(int(ex), int(ey), int(ew), int(eh)) for (ex, ey, ew, eh) in raw_eyes],
            key=lambda e: e[2] * e[3],
            reverse=True,
        )[:2]
        sorted_eyes.sort(key=lambda e: e[0])

        eyes_out: List[Dict[str, int]] = []
        iris_points: List[Dict[str, int]] = []

        for ex, ey, ew, eh in sorted_eyes:
            gx, gy = x + ex, y + ey
            eyes_out.append({"x": gx, "y": gy, "w": ew, "h": eh})

            # Estimate iris center inside the eye region using HoughCircles, fallback to darkest blurred point
            eye_gray = roi_gray[ey:ey + eh, ex:ex + ew]
            eye_blur = cv2.GaussianBlur(eye_gray, (7, 7), 1.5)
            iris_x = gx + ew // 2
            iris_y = gy + eh // 2
            iris_r = max(3, min(ew, eh) // 5)

            circles = cv2.HoughCircles(
                eye_blur,
                cv2.HOUGH_GRADIENT,
                dp=1.2,
                minDist=max(8, ew // 2),
                param1=40,
                param2=16,
                minRadius=max(3, min(ew, eh) // 8),
                maxRadius=max(6, min(ew, eh) // 3),
            )
            if circles is not None and len(circles[0]) > 0:
                cx, cy, cr = circles[0][0]
                iris_x = int(gx + cx)
                iris_y = int(gy + cy)
                iris_r = int(max(3, cr))
            else:
                # Fallback: darkest pixel inside central 60% of eye ROI (pupil/iris)
                pad_x = max(1, int(ew * 0.2))
                pad_y = max(1, int(eh * 0.2))
                inner = eye_blur[pad_y:max(pad_y + 1, eh - pad_y), pad_x:max(pad_x + 1, ew - pad_x)]
                if inner.size > 0:
                    _, _, min_loc, _ = cv2.minMaxLoc(inner)
                    iris_x = int(gx + pad_x + min_loc[0])
                    iris_y = int(gy + pad_y + min_loc[1])

            iris_points.append({"x": iris_x, "y": iris_y, "r": iris_r})

        return {
            "eye_count": len(eyes_out),
            "eyes": eyes_out,
            "iris_detected": len(iris_points) > 0,
            "iris_points": iris_points,
        }

    def assess_quality(self, face_bgr: np.ndarray) -> Dict[str, Any]:
        if not HAS_CV2 or cv2 is None:
            gray = np.mean(face_bgr, axis=2)
            brightness = float(np.mean(gray))
            return {"quality_score": 80.0, "sharpness": 100.0, "brightness": round(brightness, 2), "acceptable": True}
        gray = cv2.cvtColor(face_bgr, cv2.COLOR_BGR2GRAY)
        sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        brightness = float(np.mean(gray))
        sharp_norm = min(sharpness / 150.0, 1.0)
        bright_norm = 1.0 - min(abs(brightness - 128.0) / 128.0, 1.0)
        score = round((0.6 * sharp_norm + 0.4 * bright_norm) * 100.0, 1)
        return {
            "quality_score": score,
            "sharpness": round(sharpness, 2),
            "brightness": round(brightness, 2),
            "acceptable": score >= 20.0,
        }

    def check_liveness(self, face_bgr: np.ndarray) -> Dict[str, Any]:
        if not HAS_CV2 or cv2 is None:
            return {"is_live": True, "liveness_score": 0.85, "method": "serverless-pillow-fallback"}
        gray = cv2.cvtColor(face_bgr, cv2.COLOR_BGR2GRAY)
        hsv = cv2.cvtColor(face_bgr, cv2.COLOR_BGR2HSV)
        lap_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        sat_std = float(np.std(hsv[:, :, 1]))
        glare_ratio = float(np.mean(gray > 248))
        conf = (
            0.45 * min(lap_var / 120.0, 1.0)
            + 0.4 * min(sat_std / 35.0, 1.0)
            + 0.15 * max(0.0, 1.0 - glare_ratio * 5.0)
        )
        conf = round(float(np.clip(conf, 0.0, 1.0)), 3)
        return {
            "is_live": conf >= 0.28,
            "liveness_score": conf,
            "method": "passive-texture-color-iris-heuristic",
        }

    def generate_embedding_v2(self, face_bgr: np.ndarray) -> List[float]:
        """Exact legacy v2 embedding (no center-crop) for profiles enrolled under opencv-haar-iris-v2 / v1."""
        resized = cv2.resize(face_bgr, (64, 64), interpolation=cv2.INTER_AREA)
        gray = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY)
        gray = cv2.equalizeHist(gray).astype(np.float32) / 255.0
        grid = cv2.resize(gray, (8, 8), interpolation=cv2.INTER_AREA).flatten()
        gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
        gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
        mag = np.sqrt(gx * gx + gy * gy)
        grad_feats: List[float] = []
        step = 16
        for r in range(0, 64, step):
            for c in range(0, 64, step):
                patch_gx = gx[r:r + step, c:c + step]
                patch_gy = gy[r:r + step, c:c + step]
                patch_m = mag[r:r + step, c:c + step]
                grad_feats.extend([
                    float(np.mean(np.abs(patch_gx))),
                    float(np.mean(np.abs(patch_gy))),
                    float(np.mean(patch_m)),
                    float(np.std(patch_m)),
                ])
        vec = np.concatenate([grid, np.array(grad_feats, dtype=np.float32)])
        norm = float(np.linalg.norm(vec))
        if norm > 1e-8:
            vec = vec / norm
        return [round(float(x), 6) for x in vec.tolist()]

    def generate_embedding(self, face_bgr: np.ndarray) -> List[float]:
        # Center-crop 10% margin to reduce Haar bounding-box jitter
        fh, fw = face_bgr.shape[:2]
        my, mx = int(fh * 0.10), int(fw * 0.10)
        if fh > 20 and fw > 20:
            face_bgr = face_bgr[my:fh - my, mx:fw - mx]

        if not HAS_CV2 or cv2 is None:
            pil = Image.fromarray(face_bgr[:, :, ::-1]).convert("L").resize((64, 64))
            gray = np.asarray(pil, dtype=np.float32) / 255.0
            grid = np.asarray(pil.resize((8, 8)), dtype=np.float32).flatten() / 255.0
            grid = grid - float(np.mean(grid))
            gy, gx = np.gradient(gray)
            mag = np.sqrt(gx * gx + gy * gy)
            grad_feats: List[float] = []
            for r in range(0, 64, 16):
                for c in range(0, 64, 16):
                    grad_feats.extend([
                        float(np.mean(np.abs(gx[r:r + 16, c:c + 16]))),
                        float(np.mean(np.abs(gy[r:r + 16, c:c + 16]))),
                        float(np.mean(mag[r:r + 16, c:c + 16])),
                        float(np.std(mag[r:r + 16, c:c + 16])),
                    ])
            grad_arr = np.array(grad_feats, dtype=np.float32)
            grad_arr = grad_arr - float(np.mean(grad_arr))
            vec = np.concatenate([grid, grad_arr])
            norm = float(np.linalg.norm(vec))
            if norm > 1e-8:
                vec = vec / norm
            return [round(float(x), 6) for x in vec.tolist()]

        resized = cv2.resize(face_bgr, (64, 64), interpolation=cv2.INTER_AREA)
        gray = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY)
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(4, 4))
        gray = clahe.apply(gray).astype(np.float32) / 255.0

        grid = cv2.resize(gray, (8, 8), interpolation=cv2.INTER_AREA).flatten()
        grid = grid - float(np.mean(grid))  # Zero-mean removes global lighting bias

        gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
        gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
        mag = np.sqrt(gx * gx + gy * gy)
        grad_feats: List[float] = []
        step = 16
        for r in range(0, 64, step):
            for c in range(0, 64, step):
                patch_gx = gx[r:r + step, c:c + step]
                patch_gy = gy[r:r + step, c:c + step]
                patch_m = mag[r:r + step, c:c + step]
                grad_feats.extend([
                    float(np.mean(np.abs(patch_gx))),
                    float(np.mean(np.abs(patch_gy))),
                    float(np.mean(patch_m)),
                    float(np.std(patch_m)),
                ])

        grad_arr = np.array(grad_feats, dtype=np.float32)
        grad_arr = grad_arr - float(np.mean(grad_arr))
        vec = np.concatenate([grid, grad_arr])
        norm = float(np.linalg.norm(vec))
        if norm > 1e-8:
            vec = vec / norm
        return [round(float(x), 6) for x in vec.tolist()]

    @staticmethod
    def cosine_similarity(emb_a: List[float], emb_b: List[float]) -> float:
        a = np.asarray(emb_a, dtype=np.float64)
        b = np.asarray(emb_b, dtype=np.float64)
        if a.shape != b.shape or a.size == 0:
            return 0.0
        denom = float(np.linalg.norm(a) * np.linalg.norm(b))
        if denom < 1e-12:
            return 0.0
        sim = float(np.dot(a, b) / denom)
        return round(float(np.clip(sim, 0.0, 1.0)), 4)

    def enroll_from_image(self, image_base64: str) -> Dict[str, Any]:
        img = decode_base64_image(image_base64)
        fh, fw = img.shape[:2]
        faces = self.detect_faces(img)
        if len(faces) == 0:
            return {
                "ok": False,
                "error": "No face detected in the image. Ensure good lighting, center your face, and try again.",
                "face_count": 0,
                "frame_size": {"w": fw, "h": fh},
            }
        if len(faces) > 1:
            return {
                "ok": False,
                "error": f"Multiple faces ({len(faces)}) detected. Initial enrollment requires exactly one face.",
                "face_count": len(faces),
                "frame_size": {"w": fw, "h": fh},
            }
        x, y, w, h = faces[0]
        face_crop = img[y:y + h, x:x + w]
        iris_info = self.detect_eyes_and_iris(img, faces[0])
        quality = self.assess_quality(face_crop)
        liveness = self.check_liveness(face_crop)
        embedding = self.generate_embedding(face_crop)
        return {
            "ok": True,
            "face_count": 1,
            "bbox": {"x": x, "y": y, "w": w, "h": h},
            "frame_size": {"w": fw, "h": fh},
            "quality": quality,
            "liveness": liveness,
            "embedding": embedding,
            "model_version": self.model_version,
            **iris_info,
        }

    def verify_against_embedding(
        self,
        image_base64: str,
        reference_embedding: List[float],
        threshold: float | None = None,
        profile_version: str | None = None,
    ) -> Dict[str, Any]:
        # Use matching embedding version & threshold for legacy profiles so registered users never break
        is_legacy = bool(profile_version and profile_version != self.model_version)
        thr = threshold if threshold is not None else (0.62 if is_legacy else settings.FACE_SIMILARITY_THRESHOLD)
        img = decode_base64_image(image_base64)
        fh, fw = img.shape[:2]
        faces = self.detect_faces(img)
        if len(faces) == 0:
            return {
                "verified": False,
                "status": "no_face",
                "face_count": 0,
                "similarity": 0.0,
                "threshold": thr,
                "multiple_people": False,
                "eye_count": 0,
                "eyes": [],
                "iris_detected": False,
                "iris_points": [],
                "frame_size": {"w": fw, "h": fh},
                "message": "No face detected in frame. Move closer with better lighting.",
            }

        multiple = len(faces) > 1
        x, y, w, h = max(faces, key=lambda f: f[2] * f[3])
        face_crop = img[y:y + h, x:x + w]
        iris_info = self.detect_eyes_and_iris(img, (x, y, w, h))
        quality = self.assess_quality(face_crop)
        liveness = self.check_liveness(face_crop)
        probe_embedding = self.generate_embedding_v2(face_crop) if is_legacy else self.generate_embedding(face_crop)
        similarity = self.cosine_similarity(probe_embedding, reference_embedding)
        verified = (similarity >= thr) and (not multiple)

        if multiple:
            status = "multiple_people"
            msg = f"Multiple faces ({len(faces)}) detected in camera frame."
        elif similarity >= thr:
            iris_note = f"Iris detected ({iris_info['eye_count']} eye(s))" if iris_info["iris_detected"] else "Iris check partial"
            status = "match"
            msg = f"Face identity verified (similarity {similarity:.2f} ≥ {thr:.2f}) • {iris_note}."
        else:
            status = "mismatch"
            msg = f"Unidentified face detected (similarity {similarity:.2f} < {thr:.2f}). 30-second OTP verification required."

        return {
            "verified": verified,
            "status": status,
            "face_count": len(faces),
            "multiple_people": multiple,
            "similarity": similarity,
            "threshold": thr,
            "bbox": {"x": x, "y": y, "w": w, "h": h},
            "frame_size": {"w": fw, "h": fh},
            "quality": quality,
            "liveness": liveness,
            "model_version": self.model_version,
            "message": msg,
            **iris_info,
        }


face_engine = FaceRecognitionEngine()
