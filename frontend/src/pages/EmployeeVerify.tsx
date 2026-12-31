import React, { useState } from "react";
import { TypingPad } from "../components/TypingPad";
import { WebcamCapture } from "../components/WebcamCapture";
import { useAuth } from "../context/AuthContext";
import { api } from "../services/api";
import { TypingMetrics } from "../types";

export const EmployeeVerify: React.FC = () => {
  const { sessionId } = useAuth();
  const [faceMsg, setFaceMsg] = useState<string | null>(null);
  const [typingMsg, setTypingMsg] = useState<string | null>(null);

  const handleFace = async (base64Image: string, method: "webcam" | "upload") => {
    const { data } = await api.post("/api/vision/verify", {
      image_base64: base64Image,
      method,
      session_id: sessionId,
      run_yolo: true,
    });
    setFaceMsg(`${data.message} (status: ${data.status})`);
  };

  const handleTyping = async (metrics: TypingMetrics) => {
    const { data } = await api.post("/api/behavior/typing/analyze", {
      session_id: sessionId,
      sample: metrics,
    });
    setTypingMsg(`Anomaly score: ${data.anomaly_score}/100 — ${data.explanation}`);
  };

  return (
    <div className="grid lg:grid-cols-2 gap-6">
      <div className="enterprise-card p-5 space-y-4">
        <h2 className="text-sm font-semibold">Continuous Face & YOLO Presence Verification</h2>
        <WebcamCapture onCapture={handleFace} buttonLabel="Re-verify Face" compact />
        {faceMsg && <div className="text-xs p-3 rounded-lg bg-slate-100 dark:bg-slate-800">{faceMsg}</div>}
      </div>
      <div className="enterprise-card p-5 space-y-4">
        <h2 className="text-sm font-semibold">Typing Cadence Re-check</h2>
        <TypingPad onComplete={handleTyping} submitLabel="Verify Rhythm" />
        {typingMsg && <div className="text-xs p-3 rounded-lg bg-slate-100 dark:bg-slate-800">{typingMsg}</div>}
      </div>
    </div>
  );
};
