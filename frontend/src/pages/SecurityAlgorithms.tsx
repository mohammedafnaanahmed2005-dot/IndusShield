import React from "react";
import { Cpu, Globe, KeyRound, Lock, ShieldCheck, ScanFace } from "lucide-react";

const ALGORITHMS = [
  {
    title: "Argon2id Password Hashing",
    icon: Lock,
    summary: "Memory-hard cryptographic password hashing protecting all employee and admin credentials against GPU brute-force attacks.",
    formula: "time_cost=2, memory=64 MiB, parallelism=2",
  },
  {
    title: "JWT + Refresh-Token Rotation",
    icon: KeyRound,
    summary: "Short-lived signed access tokens paired with SHA-256 hashed refresh tokens stored server-side. Reuse triggers instant session revocation.",
    formula: "OAuth 2.0 / OIDC + PKCE ready architecture",
  },
  {
    title: "Cosine Similarity Face Matching",
    icon: ScanFace,
    summary: "OpenCV face detection and aligned 128-dim L2-normalized embeddings encrypted at rest with Fernet. Compared against calibrated threshold.",
    formula: "similarity = (A · B) / (||A|| × ||B||)",
  },
  {
    title: "Isolation Forest Typing Biometrics",
    icon: Cpu,
    summary: "Employee-specific baseline trained on WPM, key hold duration, inter-key latency, rhythm variance, and pause durations. Never stores typed text.",
    formula: "StandardScaler → IsolationForest(n_estimators=100)",
  },
  {
    title: "Haversine Geolocation Anomaly",
    icon: Globe,
    summary: "Computes great-circle distance between login events and flags impossible-travel speeds (>900 km/h). FortiGuard provider abstraction included.",
    formula: "d = 2R · arcsin(√(sin²(Δφ/2) + cos φ₁ cos φ₂ sin²(Δλ/2)))",
  },
  {
    title: "Adaptive Weighted Risk Engine",
    icon: ShieldCheck,
    summary: "Central scoring engine with hard security overrides. Confirmed face mismatch immediately suspends the session and cannot be bypassed by OTP.",
    formula: "Face 35% + Typing 25% + Device 15% + Location 15% + Session 10%",
  },
];

export const SecurityAlgorithms: React.FC = () => {
  return (
    <div className="space-y-6">
      <div className="enterprise-card p-5">
        <h2 className="text-base font-bold">Security Algorithms & AI Architecture</h2>
        <p className="text-xs text-slate-500 mt-1">
          Transparent explanation of every cryptographic, computer vision, behavioural ML, and risk-scoring algorithm powering the platform.
        </p>
      </div>
      <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-5">
        {ALGORITHMS.map((alg) => {
          const Icon = alg.icon;
          return (
            <div key={alg.title} className="enterprise-card p-5 space-y-3">
              <div className="w-10 h-10 rounded-lg bg-blue-50 dark:bg-blue-900/30 text-blue-600 dark:text-blue-400 flex items-center justify-center">
                <Icon className="w-5 h-5" />
              </div>
              <h3 className="font-semibold text-sm">{alg.title}</h3>
              <p className="text-xs text-slate-600 dark:text-slate-400 leading-relaxed">{alg.summary}</p>
              <div className="text-[11px] font-mono bg-slate-100 dark:bg-slate-800 px-3 py-1.5 rounded-lg text-slate-700 dark:text-slate-300">
                {alg.formula}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};
