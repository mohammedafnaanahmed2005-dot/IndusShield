"""Typing behavioural biometrics using StandardScaler and Isolation Forest.

Privacy guarantee: Only numeric timing features (WPM, hold duration, inter-key
latency, rhythm variance, pause duration) are processed or stored. Typed text
and password keystrokes are NEVER collected.
"""
from __future__ import annotations

from typing import Any, Dict, List

import numpy as np

try:
    from sklearn.ensemble import IsolationForest
    from sklearn.preprocessing import StandardScaler
    HAS_SKLEARN = True
except ImportError:
    IsolationForest = None  # type: ignore
    StandardScaler = None  # type: ignore
    HAS_SKLEARN = False

FEATURE_KEYS = ("wpm", "avg_hold_ms", "avg_inter_key_ms", "rhythm_variance", "avg_pause_ms")


def _to_vector(sample: Dict[str, float]) -> np.ndarray:
    return np.array([float(sample[k]) for k in FEATURE_KEYS], dtype=np.float64)


class TypingBehaviorEngine:
    def compute_baseline(self, samples: List[Dict[str, float]]) -> Dict[str, Any]:
        """Compute employee-specific statistical baseline from calibration samples."""
        if not samples:
            raise ValueError("At least one typing sample is required for calibration.")
        matrix = np.vstack([_to_vector(s) for s in samples])
        means = matrix.mean(axis=0)
        stds = np.where(matrix.std(axis=0) < 1e-3, 1.0, matrix.std(axis=0))
        return {
            "baseline_wpm": round(float(means[0]), 2),
            "avg_hold_ms": round(float(means[1]), 2),
            "avg_inter_key_ms": round(float(means[2]), 2),
            "rhythm_variance": round(float(means[3]), 2),
            "avg_pause_ms": round(float(means[4]), 2),
            "sample_count": len(samples),
            "samples_json": [{k: round(float(s[k]), 2) for k in FEATURE_KEYS} for s in samples[-20:]],
            "scaler_params": {
                "mean": [round(float(x), 4) for x in means.tolist()],
                "std": [round(float(x), 4) for x in stds.tolist()],
            },
        }

    def analyze(
        self,
        sample: Dict[str, float],
        baseline: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Evaluate a typing sample against an employee baseline using Isolation Forest + z-score."""
        probe = _to_vector(sample).reshape(1, -1)
        stored_samples = baseline.get("samples_json") or []
        base_vec = np.array([
            float(baseline.get("baseline_wpm", 45.0)),
            float(baseline.get("avg_hold_ms", 95.0)),
            float(baseline.get("avg_inter_key_ms", 120.0)),
            float(baseline.get("rhythm_variance", 18.0)),
            float(baseline.get("avg_pause_ms", 350.0)),
        ], dtype=np.float64)

        if len(stored_samples) >= 3:
            train = np.vstack([_to_vector(s) for s in stored_samples])
        else:
            # Synthesize tight neighborhood around employee's baseline for IsolationForest
            rng = np.random.default_rng(42)
            spread = np.maximum(np.abs(base_vec) * 0.12, np.array([4.0, 10.0, 14.0, 5.0, 45.0]))
            train = base_vec + rng.normal(0, spread, size=(24, 5))
            train = np.clip(train, 1.0, None)

        if HAS_SKLEARN and StandardScaler is not None and IsolationForest is not None:
            scaler = StandardScaler()
            train_scaled = scaler.fit_transform(train)
            probe_scaled = scaler.transform(probe)

            iso = IsolationForest(
                n_estimators=100,
                contamination=0.1,
                random_state=42,
            )
            iso.fit(train_scaled)
            raw_pred = int(iso.predict(probe_scaled)[0])  # 1 = normal, -1 = anomaly
            raw_decision = float(iso.decision_function(probe_scaled)[0])
        else:
            # Lightweight NumPy z-score fallback for serverless environments
            t_mean = train.mean(axis=0)
            t_std = np.where(train.std(axis=0) < 1e-3, 1.0, train.std(axis=0))
            probe_scaled = (probe - t_mean) / t_std
            mean_abs_z = float(np.mean(np.abs(probe_scaled[0])))
            raw_pred = -1 if mean_abs_z > 2.2 else 1
            raw_decision = float(0.25 - mean_abs_z * 0.12)

        # Feature-wise z-distance from employee baseline
        z_scores = np.abs(probe_scaled[0])
        mean_z = float(np.mean(z_scores))
        max_z = float(np.max(z_scores))

        # Combine Isolation Forest score and statistical deviation into 0..100 anomaly score
        iso_component = float(np.clip((0.25 - raw_decision) * 140.0, 0.0, 100.0))
        z_component = float(np.clip(mean_z * 22.0 + max_z * 8.0, 0.0, 100.0))
        anomaly_score = round(float(np.clip(0.5 * iso_component + 0.5 * z_component, 0.0, 100.0)), 1)
        is_anomaly = anomaly_score >= 45.0 or (raw_pred == -1 and anomaly_score >= 35.0)

        reasons: List[str] = []
        wpm_delta = sample["wpm"] - base_vec[0]
        if abs(wpm_delta) > max(12.0, base_vec[0] * 0.35):
            reasons.append(f"WPM shifted from {base_vec[0]:.0f} to {sample['wpm']:.0f}")
        iki_delta = sample["avg_inter_key_ms"] - base_vec[2]
        if abs(iki_delta) > max(30.0, base_vec[2] * 0.35):
            reasons.append(f"Inter-key latency changed ({base_vec[2]:.0f} ms → {sample['avg_inter_key_ms']:.0f} ms)")
        rv_delta = sample["rhythm_variance"] - base_vec[3]
        if abs(rv_delta) > max(10.0, base_vec[3] * 0.5):
            reasons.append(f"Rhythm variance deviated ({base_vec[3]:.1f} → {sample['rhythm_variance']:.1f})")
        if not reasons:
            reasons.append("Typing cadence matches employee baseline.")

        return {
            "anomaly_score": anomaly_score,
            "is_anomaly": is_anomaly,
            "isolation_forest_label": "anomaly" if raw_pred == -1 else "normal",
            "decision_score": round(raw_decision, 4),
            "baseline_wpm": round(float(base_vec[0]), 2),
            "current_wpm": round(float(sample["wpm"]), 2),
            "baseline_inter_key_ms": round(float(base_vec[2]), 2),
            "current_inter_key_ms": round(float(sample["avg_inter_key_ms"]), 2),
            "explanation": "; ".join(reasons),
        }


typing_engine = TypingBehaviorEngine()
