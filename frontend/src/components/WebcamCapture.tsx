import React, { useEffect, useRef, useState } from "react";
import { Camera, Pause, Play, RefreshCw, Upload } from "lucide-react";
import { FaceOverlayData } from "../types";

interface WebcamCaptureProps {
  onCapture: (base64Image: string, method: "webcam" | "upload") => void;
  onAutoDetect?: (base64Image: string) => void;
  buttonLabel?: string;
  compact?: boolean;
  autoStart?: boolean;
  autoIntervalMs?: number;
  overlay?: FaceOverlayData | null;
}

export const WebcamCapture: React.FC<WebcamCaptureProps> = ({
  onCapture,
  onAutoDetect,
  buttonLabel = "Capture & Verify Face",
  compact = false,
  autoStart = false,
  autoIntervalMs = 1500,
  overlay = null,
}) => {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const overlayCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const [active, setActive] = useState(false);
  const [snapshotUrl, setSnapshotUrl] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const startingRef = useRef(false);

  const stopCamera = () => {
    startingRef.current = false;
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    setActive(false);
  };

  const startCamera = async () => {
    if (startingRef.current || streamRef.current) return;
    startingRef.current = true;
    setError(null);
    setSnapshotUrl(null);
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      setError("Browser camera API unavailable (requires localhost or HTTPS). Use Upload Photo below.");
      setActive(false);
      startingRef.current = false;
      return;
    }
    try {
      let stream: MediaStream;
      try {
        stream = await navigator.mediaDevices.getUserMedia({
          video: { width: { ideal: 640 }, height: { ideal: 480 }, facingMode: "user" },
          audio: false,
        });
      } catch {
        // Fallback to generic video constraint for laptop/USB cameras that reject ideal dimensions
        stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: false });
      }
      streamRef.current = stream;
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        await videoRef.current.play();
      }
      setError(null);
      setActive(true);
    } catch (err) {
      if (!streamRef.current) {
        const name = err instanceof Error ? err.name : "CameraError";
        const hint =
          name === "NotAllowedError"
            ? "Camera permission denied. Allow camera in your browser address bar, then click Start Camera."
            : name === "NotReadableError"
            ? "Camera is busy in another app/tab. Close the other app and click Start Camera."
            : "No webcam detected or camera blocked. Click Start Camera to retry or Upload Photo.";
        setError(hint);
        setActive(false);
      }
    } finally {
      startingRef.current = false;
    }
  };

  useEffect(() => {
    if (autoStart) {
      startCamera();
    }
    return () => stopCamera();
  }, [autoStart]);

  // Periodic fast automatic face & iris detection preview (320x240 for zero-lag)
  useEffect(() => {
    if (!active || snapshotUrl || !onAutoDetect) return;
    const detectOnce = () => {
      const video = videoRef.current;
      const canvas = canvasRef.current;
      if (!video || !canvas || video.readyState < 2) return;
      canvas.width = 320;
      canvas.height = 240;
      const ctx = canvas.getContext("2d");
      if (!ctx) return;
      ctx.drawImage(video, 0, 0, 320, 240);
      const dataUrl = canvas.toDataURL("image/jpeg", 0.55);
      onAutoDetect(dataUrl);
    };
    const initial = window.setTimeout(detectOnce, 350);
    const id = window.setInterval(detectOnce, autoIntervalMs);
    return () => {
      window.clearTimeout(initial);
      window.clearInterval(id);
    };
  }, [active, snapshotUrl, onAutoDetect, autoIntervalMs]);

  // Draw Face Bounding Box + Eye Boxes + Iris Center Circles
  useEffect(() => {
    const cvs = overlayCanvasRef.current;
    if (!cvs) return;
    const ctx = cvs.getContext("2d");
    if (!ctx) return;
    ctx.clearRect(0, 0, cvs.width, cvs.height);
    if (!overlay || !overlay.frame_size) return;

    const sx = cvs.width / overlay.frame_size.w;
    const sy = cvs.height / overlay.frame_size.h;
    const isMatch = overlay.status === "match";
    const boxColor = isMatch ? "#10B981" : overlay.status === "mismatch" ? "#EF4444" : "#F59E0B";

    if (overlay.bbox) {
      const { x, y, w, h } = overlay.bbox;
      ctx.strokeStyle = boxColor;
      ctx.lineWidth = 3;
      ctx.strokeRect(x * sx, y * sy, w * sx, h * sy);
      ctx.fillStyle = boxColor;
      ctx.font = "bold 13px Inter, sans-serif";
      const label = isMatch
        ? "FACE & IRIS MATCH"
        : overlay.status === "mismatch"
        ? "UNIDENTIFIED FACE"
        : "FACE & IRIS TRACKED";
      ctx.fillText(label, x * sx, Math.max(14, y * sy - 6));
    }

    if (overlay.eyes) {
      ctx.strokeStyle = "#38BDF8";
      ctx.lineWidth = 2;
      for (const e of overlay.eyes) {
        ctx.strokeRect(e.x * sx, e.y * sy, e.w * sx, e.h * sy);
      }
    }

    if (overlay.iris_points) {
      for (const pt of overlay.iris_points) {
        ctx.beginPath();
        ctx.arc(pt.x * sx, pt.y * sy, Math.max(4, pt.r * sx), 0, Math.PI * 2);
        ctx.strokeStyle = "#22C55E";
        ctx.lineWidth = 2;
        ctx.stroke();

        ctx.beginPath();
        ctx.arc(pt.x * sx, pt.y * sy, 2.5, 0, Math.PI * 2);
        ctx.fillStyle = "#22C55E";
        ctx.fill();
      }
    }
  }, [overlay, snapshotUrl]);

  const captureSnapshot = () => {
    if (!videoRef.current || !canvasRef.current) return;
    const video = videoRef.current;
    const canvas = canvasRef.current;
    canvas.width = video.videoWidth || 640;
    canvas.height = video.videoHeight || 480;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
    const dataUrl = canvas.toDataURL("image/jpeg", 0.88);
    setSnapshotUrl(dataUrl);
    onCapture(dataUrl, "webcam");
  };

  const handleFileUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result === "string") {
        setSnapshotUrl(reader.result);
        onCapture(reader.result, "upload");
      }
    };
    reader.readAsDataURL(file);
  };

  return (
    <div className="space-y-3">
      <div className={`relative rounded-xl overflow-hidden bg-slate-900 border border-slate-700 ${compact ? "aspect-video max-h-60" : "aspect-video"}`}>
        <video ref={videoRef} muted playsInline className={`w-full h-full object-cover ${active && !snapshotUrl ? "block" : "hidden"}`} />
        {snapshotUrl && (
          <img src={snapshotUrl} alt="Captured face" className="w-full h-full object-contain bg-slate-950" />
        )}
        <canvas
          ref={overlayCanvasRef}
          width={640}
          height={480}
          className="absolute inset-0 w-full h-full pointer-events-none"
        />
        {!active && !snapshotUrl && (
          <div className="absolute inset-0 flex flex-col items-center justify-center text-slate-400 p-4 text-center">
            <Camera className="w-8 h-8 mb-2 opacity-60" />
            <span className="text-xs">Webcam inactive. Start camera or upload a photo.</span>
          </div>
        )}
        {active && (
          <div className="absolute top-3 left-3 flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-red-600/90 text-white text-[11px] font-semibold">
            <span className="w-2 h-2 rounded-full bg-white animate-pulse" />
            CAMERA LIVE
          </div>
        )}
      </div>
      <canvas ref={canvasRef} className="hidden" />

      {error && <div className="text-xs text-amber-600 dark:text-amber-400 bg-amber-50 dark:bg-amber-900/20 px-3 py-2 rounded-lg">{error}</div>}

      <div className="flex flex-wrap gap-2">
        {!active ? (
          <button type="button" onClick={startCamera} className="btn-secondary">
            <Play className="w-4 h-4" /> Start Camera
          </button>
        ) : (
          <>
            <button type="button" onClick={() => { setSnapshotUrl(null); captureSnapshot(); }} className="btn-primary">
              <RefreshCw className="w-4 h-4" /> {buttonLabel}
            </button>
            <button type="button" onClick={stopCamera} className="btn-secondary">
              <Pause className="w-4 h-4" /> Pause Camera
            </button>
          </>
        )}
        {snapshotUrl && active && (
          <button type="button" onClick={() => setSnapshotUrl(null)} className="btn-secondary">
            Live View
          </button>
        )}
        <label className="btn-secondary cursor-pointer">
          <Upload className="w-4 h-4" /> Upload Photo
          <input type="file" accept="image/jpeg,image/png,image/webp" className="hidden" onChange={handleFileUpload} />
        </label>
      </div>
    </div>
  );
};
