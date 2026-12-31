import React, { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  ArrowLeft,
  CheckCircle2,
  Eye,
  KeyRound,
  Mail,
  ShieldAlert,
  ShieldBan,
  Timer,
  UserCheck,
} from "lucide-react";
import { WebcamCapture } from "../components/WebcamCapture";
import { useAuth } from "../context/AuthContext";
import { api } from "../services/api";
import { FaceOverlayData } from "../types";
import { playCountdownTick, playSecurityAlarm, playValidChime, unlockAudio } from "../utils/alertSound";

type BlockReason = "facial_mismatch" | "unregistered_email" | "otp_failed" | "location_mismatch" | null;

export const EmployeeLogin: React.FC = () => {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [locationHint, setLocationHint] = useState("auto");
  const [capturedFace, setCapturedFace] = useState<{ base64: string; method: "webcam" | "upload" } | null>(null);
  const [faceOverlay, setFaceOverlay] = useState<FaceOverlayData | null>(null);
  const [faceResult, setFaceResult] = useState<{
    similarity?: number;
    status?: string;
    message?: string;
    eye_count?: number;
    iris_detected?: boolean;
  } | null>(null);

  // Typing speed tracking (numeric timing ONLY — password text is never sent as biometric data)
  const typingStartRef = useRef<number | null>(null);
  const keyDownTimesRef = useRef<Record<string, number>>({});
  const holdMsRef = useRef<number[]>([]);
  const ikiMsRef = useRef<number[]>([]);
  const lastKeyUpRef = useRef<number | null>(null);
  const [elapsedSeconds, setElapsedSeconds] = useState(0);
  const [liveWpm, setLiveWpm] = useState(0);

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [typingNote, setTypingNote] = useState<string | null>(null);

  // 30-second Email OTP screen state
  const [otpModal, setOtpModal] = useState(false);
  const [otpId, setOtpId] = useState<string | null>(null);
  const [otpCode, setOtpCode] = useState("");
  const [otpMessage, setOtpMessage] = useState<string | null>(null);
  const [otpPurpose, setOtpPurpose] = useState<"login_otp" | "unidentified_face_challenge">("login_otp");
  const [sandboxOtp, setSandboxOtp] = useState<string | null>(null);
  const [countdown, setCountdown] = useState<number | null>(null);
  const [sessionId, setSessionId] = useState<string | null>(null);

  // Block state
  const [blocked, setBlocked] = useState(false);
  const [blockReason, setBlockReason] = useState<BlockReason>(null);
  const [capturedSnapshot, setCapturedSnapshot] = useState<string | null>(null);
  const [capturedAddress, setCapturedAddress] = useState<string | null>(null);

  const { setAuth } = useAuth();
  const navigate = useNavigate();
  const expectedSeconds = 15;

  // Live typing stopwatch in seconds
  useEffect(() => {
    const id = window.setInterval(() => {
      if (typingStartRef.current && !otpModal && !blocked) {
        const secs = (performance.now() - typingStartRef.current) / 1000;
        setElapsedSeconds(Math.round(secs * 10) / 10);
        const totalChars = email.length + password.length;
        const words = Math.max(0.2, totalChars / 5);
        setLiveWpm(secs > 0.4 ? Math.min(220, Math.round((words / (secs / 60)) * 10) / 10) : 0);
      }
    }, 200);
    return () => window.clearInterval(id);
  }, [email, password, otpModal, blocked]);

  // 30-second OTP countdown timer
  useEffect(() => {
    if (!otpModal || countdown === null || blocked) return;
    if (countdown <= 0) {
      playSecurityAlarm("CRITICAL");
      setBlockReason("otp_failed");
      setBlocked(true);
      setOtpModal(false);
      setError(`30-second OTP verification window expired for ${email.trim()}. Access blocked.`);
      api
        .post("/api/security/otp/timeout", {
          otp_id: otpId,
          session_id: sessionId,
          email: email.trim(),
          reason: "login_otp_timeout",
        })
        .catch(() => {});
      return;
    }
    if (countdown <= 10) {
      playCountdownTick();
    }
    const timer = window.setTimeout(() => setCountdown((c) => (c !== null ? c - 1 : null)), 1000);
    return () => window.clearTimeout(timer);
  }, [otpModal, countdown, blocked, otpId, sessionId, email]);

  const onFieldKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    const now = performance.now();
    if (!typingStartRef.current) typingStartRef.current = now;
    if (!keyDownTimesRef.current[e.code]) {
      keyDownTimesRef.current[e.code] = now;
      if (lastKeyUpRef.current !== null) {
        const iki = now - lastKeyUpRef.current;
        if (iki > 5 && iki < 4000) ikiMsRef.current.push(iki);
      }
    }
  };

  const onFieldKeyUp = (e: React.KeyboardEvent<HTMLInputElement>) => {
    const now = performance.now();
    const down = keyDownTimesRef.current[e.code];
    if (down) {
      const hold = now - down;
      if (hold > 5 && hold < 1500) holdMsRef.current.push(hold);
      delete keyDownTimesRef.current[e.code];
    }
    lastKeyUpRef.current = now;
  };

  const previewBusyRef = useRef(false);

  const handleAutoDetect = async (base64Image: string) => {
    if (previewBusyRef.current || otpModal || blocked) return;
    previewBusyRef.current = true;
    try {
      const { data } = await api.post("/api/vision/detect-preview", {
        image_base64: base64Image,
        method: "webcam",
        run_yolo: false,
      });
      if (data.face_detected) {
        setCapturedFace({ base64: base64Image, method: "webcam" });
        setFaceOverlay({
          bbox: data.bbox,
          eyes: data.eyes,
          iris_points: data.iris_points,
          frame_size: data.frame_size,
          status: "detected",
        });
        setFaceResult({
          status: "detected",
          eye_count: data.eye_count,
          iris_detected: data.iris_detected,
          message: `Face locked • ${data.eye_count ?? 0} eye(s) • Iris ${data.iris_detected ? "detected ✓" : "scanning..."}`,
        });
      }
    } catch {
      // ignore transient frame error
    } finally {
      previewBusyRef.current = false;
    }
  };

  const handleFaceCapture = (base64Image: string, method: "webcam" | "upload") => {
    unlockAudio();
    setCapturedFace({ base64: base64Image, method });
    setFaceOverlay(null);
    setFaceResult({ message: "Face snapshot captured. Click Sign In Securely to verify identity." });
  };

  const handleLoginSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    unlockAudio();
    setError(null);
    setTypingNote(null);

    if (!email.trim() || !password) {
      setError("Please enter your registered email and password.");
      return;
    }
    if (!capturedFace) {
      playSecurityAlarm("WARNING");
      setError("Please wait for automatic face detection or upload a photo on the left panel.");
      return;
    }

    setBusy(true);
    try {
      // 1. Verify registered employee email & password
      const { data: login } = await api.post("/api/auth/employee/login", {
        email: email.trim(),
        password,
        location_hint: locationHint,
      });
      setAuth(login.access_token, login.refresh_token, login.session_id, login.user);
      setSessionId(login.session_id);

      // 2. Verify captured face against admin-enrolled face template
      const { data: face } = await api.post("/api/vision/verify", {
        image_base64: capturedFace.base64,
        method: capturedFace.method,
        session_id: login.session_id,
        run_yolo: true,
      });
      setFaceResult(face);
      setFaceOverlay({
        bbox: face.bbox,
        eyes: face.eyes,
        iris_points: face.iris_points,
        frame_size: face.frame_size,
        status: face.status,
      });

      const addrText = `${face.location_label || login.user?.location_label || "Registered Location"} (IP: ${face.ip_address || "127.0.0.1"})`;
      setCapturedAddress(addrText);
      setCapturedSnapshot(capturedFace.base64);

      // Facial mismatch -> ask 30s OTP (NO passcode given) + loud alarm + block on failure/timeout
      if (face.status === "mismatch") {
        playSecurityAlarm("CRITICAL");
        setBlockReason("facial_mismatch");
        setOtpPurpose("unidentified_face_challenge");
        setSandboxOtp(null);
        const { data: otp } = await api.post("/api/security/otp/send", {
          session_id: login.session_id,
          purpose: "unidentified_face_challenge",
          expires_in_seconds: 30,
        });
        setOtpId(otp.otp_id);
        setOtpMessage(
          `Unidentified facial detected for ${email.trim()} at ${addrText}. Enter OTP within 30 seconds or access will be BLOCKED.`
        );
        setOtpCode("");
        setCountdown(30);
        setOtpModal(true);
        return;
      }

      if (face.status === "no_face") {
        playSecurityAlarm("WARNING");
        setError("No face detected in frame. Center your face in the camera and try again.");
        return;
      }

      if (face.status === "multiple_people") {
        playSecurityAlarm("HIGH");
        setError("Multiple people detected in camera frame. Only the registered employee may be present.");
        return;
      }

      if (face.status === "not_enrolled") {
        playSecurityAlarm("WARNING");
        setError("No face template enrolled for this account. Ask Admin to enroll your face.");
        return;
      }

      // 3. Evaluate typing speed & duration
      const durationSecs = typingStartRef.current
        ? Math.max(0.5, Math.round(((performance.now() - typingStartRef.current) / 1000) * 100) / 100)
        : elapsedSeconds || 4.0;
      const holds = holdMsRef.current;
      const ikis = ikiMsRef.current;
      const avgHold = holds.length ? holds.reduce((a, b) => a + b, 0) / holds.length : 95;
      const avgIki = ikis.length ? ikis.reduce((a, b) => a + b, 0) / ikis.length : 120;
      const variance = ikis.length > 1
        ? Math.sqrt(ikis.reduce((sum, v) => sum + Math.pow(v - avgIki, 2), 0) / ikis.length)
        : 15;
      const totalWords = Math.max(1, (email.length + password.length) / 5);
      const computedWpm = Math.min(220, Math.round((totalWords / (durationSecs / 60)) * 10) / 10);

      const { data: typing } = await api.post("/api/behavior/typing/analyze", {
        session_id: login.session_id,
        sample: {
          wpm: computedWpm,
          avg_hold_ms: Math.round(avgHold * 10) / 10,
          avg_inter_key_ms: Math.round(avgIki * 10) / 10,
          rhythm_variance: Math.round(variance * 10) / 10,
          avg_pause_ms: 280,
          duration_seconds: durationSecs,
        },
      });
      setTypingNote(
        `Typing: ${computedWpm} WPM in ${durationSecs}s (limit ${typing.expected_typing_seconds}s)`
      );

      // 4. Face matched! Proceed to 30-second Email OTP verification screen
      playValidChime();
      setOtpPurpose("login_otp");
      const { data: otp } = await api.post("/api/security/otp/send", {
        session_id: login.session_id,
        purpose: "login_otp",
        expires_in_seconds: 30,
      });
      setOtpId(otp.otp_id);
      setOtpMessage(otp.message);
      setSandboxOtp(otp.sandbox_otp || null);
      setOtpCode("");
      setCountdown(30);
      setOtpModal(true);
    } catch (err: unknown) {
      const status = (err as { response?: { status?: number } })?.response?.status;
      const msg = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      const locLabel =
        locationHint === "auto"
          ? "Registered Location"
          : locationHint === "london"
          ? "London Foreign Proxy"
          : locationHint === "mumbai"
          ? "Mumbai Gateway"
          : locationHint === "rgia"
          ? "RGIA Airport"
          : locationHint === "hitec_city"
          ? "HITEC City"
          : "Hyderabad HQ";

      if (status === 405) {
        playSecurityAlarm("WARNING");
        setError(
          "HTTP 405 Method Not Allowed: Vercel routed this request to the frontend. Confirm this deployment uses the repository root with the frontend and backend services, and remove any incorrect VITE_API_URL override."
        );
      } else if (typeof msg === "string" && msg.startsWith("INVALID_PASSWORD:")) {
        playSecurityAlarm("WARNING");
        setError("Incorrect password for this registered account. Please try again.");
      } else if (typeof msg === "string" && msg.startsWith("UNREGISTERED_USER:")) {
        // Unregistered email -> ask 30s OTP (NO passcode given) and show facial image
        playSecurityAlarm("CRITICAL");
        setCapturedSnapshot(capturedFace.base64);
        setCapturedAddress(locLabel);
        setBlockReason("unregistered_email");
        setOtpPurpose("unidentified_face_challenge");
        setOtpId(null);
        setSandboxOtp(null);
        setOtpMessage(
          `Unidentified user (${email.trim()}) at ${locLabel}. Enter OTP within 30 seconds or access will be BLOCKED.`
        );
        setOtpCode("");
        setCountdown(30);
        setOtpModal(true);
      } else if (status === 403) {
        playSecurityAlarm("CRITICAL");
        setCapturedSnapshot(capturedFace.base64);
        setCapturedAddress(locLabel);
        setBlockReason("location_mismatch");
        setBlocked(true);
        setError(msg || "Access Blocked due to location or account status.");
      } else {
        playSecurityAlarm("WARNING");
        setError(msg || "Sign in failed. Please try again.");
      }
    } finally {
      setBusy(false);
    }
  };

  const handleVerifyOtp = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    if (blocked) return;
    unlockAudio();
    setError(null);
    setBusy(true);
    if (otpPurpose === "unidentified_face_challenge" && !otpId) {
      playSecurityAlarm("CRITICAL");
      setError(`Unidentified User – Access Blocked (${email.trim()}).`);
      setBlockReason("unregistered_email");
      setBlocked(true);
      setOtpModal(false);
      setCountdown(null);
      setBusy(false);
      return;
    }
    try {
      await api.post("/api/security/otp/verify", {
        otp_id: otpId,
        session_id: sessionId,
        code: otpCode.trim(),
      });
      playValidChime();
      setCountdown(null);
      setOtpModal(false);
      navigate("/employee");
    } catch (err: unknown) {
      playSecurityAlarm("CRITICAL");
      const msg = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail || "Invalid OTP code.";
      setError(msg);
      setBlockReason((prev) => prev || "otp_failed");
      setBlocked(true);
      setOtpModal(false);
      setCountdown(null);
    } finally {
      setBusy(false);
    }
  };

  const overTime = elapsedSeconds > expectedSeconds;

  const blockHeading =
    blockReason === "facial_mismatch"
      ? "Unidentified User – Access Blocked"
      : blockReason === "unregistered_email"
      ? "Unregistered Email – Access Blocked"
      : blockReason === "otp_failed"
      ? "OTP Verification Failed – Access Blocked"
      : "Access Blocked";

  return (
    <div className="min-h-screen bg-slate-100 dark:bg-slate-950 flex items-center justify-center p-6">
      <div className="w-full max-w-5xl enterprise-card p-6 md:p-8 shadow-xl space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-200 dark:border-slate-800 pb-4">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-blue-600 text-white flex items-center justify-center">
              <UserCheck className="w-5 h-5" />
            </div>
            <div>
              <h1 className="text-xl font-bold text-slate-900 dark:text-white">Employee Adaptive Sign In</h1>
              <p className="text-xs text-slate-500">
                1. Email & Password + Face Verification → 2. 30-Second Email OTP → 3. Employee Portal
              </p>
            </div>
          </div>
          <Link to="/" className="inline-flex items-center gap-1.5 text-xs text-slate-500 hover:text-blue-600">
            <ArrowLeft className="w-3.5 h-3.5" /> Back to portal selection
          </Link>
        </div>

        {error && (
          <div className="text-xs text-red-700 dark:text-red-300 bg-red-50 dark:bg-red-900/25 border border-red-200 dark:border-red-800 px-3.5 py-2.5 rounded-lg font-medium">
            {error}
          </div>
        )}

        {blocked ? (
          <div className="p-8 rounded-xl bg-red-600 text-white text-center space-y-4">
            <ShieldBan className="w-12 h-12 mx-auto" />
            <div className="text-xl font-bold">{blockHeading}</div>
            <p className="text-sm opacity-95 max-w-md mx-auto">
              {blockReason === "facial_mismatch"
                ? `Captured face did not match the enrolled template for ${email.trim()}.`
                : blockReason === "unregistered_email"
                ? `The email ${email.trim()} is not registered by an administrator.`
                : blockReason === "otp_failed"
                ? `OTP verification failed or exceeded the 30-second limit for ${email.trim()}.`
                : `Access was blocked for ${email.trim()}.`}
            </p>
            {capturedSnapshot && (
              <div className="max-w-xs mx-auto bg-black/25 p-2.5 rounded-xl border border-white/25 space-y-1">
                <img src={capturedSnapshot} alt="Captured unidentified face" className="w-full rounded-lg object-cover max-h-44" />
                <div className="text-[11px] font-mono opacity-95">Email: {email}</div>
                {capturedAddress && <div className="text-[11px] font-mono opacity-85">Address: {capturedAddress}</div>}
              </div>
            )}
            <button onClick={() => window.location.reload()} className="mt-2 px-5 py-2 rounded-lg bg-white text-red-700 text-xs font-semibold">
              Return to Login
            </button>
          </div>
        ) : otpModal ? (
          <form onSubmit={handleVerifyOtp} className={`max-w-lg mx-auto space-y-4 p-6 rounded-xl border-2 ${
            otpPurpose === "unidentified_face_challenge"
              ? "border-red-500 bg-red-50/50 dark:bg-red-950/25"
              : "border-blue-500 bg-blue-50/40 dark:bg-blue-950/20"
          }`}>
            <div className="flex items-center justify-between gap-2">
              <div className={`flex items-center gap-2 text-sm font-bold ${
                otpPurpose === "unidentified_face_challenge"
                  ? "text-red-700 dark:text-red-300"
                  : "text-blue-700 dark:text-blue-300"
              }`}>
                <Mail className="w-4 h-4" />
                {otpPurpose === "unidentified_face_challenge"
                  ? "Unidentified User — 30s OTP Verification"
                  : "Face Verified — Enter Email OTP"}
              </div>
              {countdown !== null && (
                <span className={`inline-flex items-center gap-1 px-3 py-1 rounded-full text-white text-xs font-bold font-mono ${
                  countdown <= 10 || otpPurpose === "unidentified_face_challenge" ? "bg-red-600 animate-pulse" : "bg-blue-600"
                }`}>
                  <Timer className="w-3.5 h-3.5" /> {countdown}s
                </span>
              )}
            </div>
            {otpPurpose === "unidentified_face_challenge" && capturedSnapshot && (
              <div className="flex items-center gap-3 p-2.5 rounded-lg bg-white dark:bg-slate-900 border border-red-200 dark:border-red-800">
                <img src={capturedSnapshot} alt="Captured face" className="w-16 h-16 rounded-md object-cover shrink-0" />
                <div className="text-xs space-y-0.5">
                  <div className="font-bold text-red-600">UNIDENTIFIED USER DETECTED</div>
                  <div className="font-mono text-slate-700 dark:text-slate-200">Email: {email}</div>
                  {capturedAddress && <div className="font-mono text-slate-500">Address: {capturedAddress}</div>}
                </div>
              </div>
            )}
            <p className="text-xs text-slate-600 dark:text-slate-300">{otpMessage}</p>
            {typingNote && <p className="text-xs text-slate-500">{typingNote}</p>}
            {sandboxOtp && otpPurpose === "login_otp" && (
              <div className="text-xs px-3 py-2 rounded-lg bg-emerald-50 dark:bg-emerald-900/25 border border-emerald-200 dark:border-emerald-800 text-emerald-800 dark:text-emerald-200">
                Local SMTP Sandbox Code: <strong className="font-mono tracking-widest text-sm">{sandboxOtp}</strong>
              </div>
            )}
            <div className="flex gap-2">
              <input
                autoFocus
                required
                value={otpCode}
                onChange={(e) => setOtpCode(e.target.value)}
                placeholder="Enter 6-digit OTP"
                className="input-field font-mono"
              />
              <button type="submit" disabled={busy || !otpCode.trim()} className="btn-primary shrink-0">
                {busy ? "Verifying..." : "Verify OTP"}
              </button>
            </div>
          </form>
        ) : (
          <div className="grid md:grid-cols-2 gap-6 items-start">
            {/* LEFT SIDE: Automatic Face & Iris Detection */}
            <div className="space-y-3 p-4 rounded-xl bg-slate-50 dark:bg-slate-800/40 border border-slate-200 dark:border-slate-800">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold flex items-center gap-2 text-slate-900 dark:text-white">
                  <Eye className="w-4 h-4 text-teal-500" /> Automatic Face & Iris Detection
                </h2>
                {capturedFace ? (
                  <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-emerald-600">
                    <CheckCircle2 className="w-3.5 h-3.5" /> Locked
                  </span>
                ) : (
                  <span className="text-[11px] text-amber-600 font-medium">Scanning...</span>
                )}
              </div>

              <WebcamCapture
                autoStart
                autoIntervalMs={750}
                onAutoDetect={handleAutoDetect}
                onCapture={handleFaceCapture}
                buttonLabel="Capture Face & Iris"
                overlay={faceOverlay}
              />

              {faceResult && (
                <div className={`p-3 rounded-lg text-xs border ${
                  faceResult.status === "match" || faceResult.status === "detected"
                    ? "bg-emerald-50 dark:bg-emerald-900/20 border-emerald-200 text-emerald-700 dark:text-emerald-300"
                    : "bg-slate-100 dark:bg-slate-800 border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-300"
                }`}>
                  <div className="font-semibold">{faceResult.message}</div>
                  {(typeof faceResult.eye_count === "number" || typeof faceResult.similarity === "number") && (
                    <div className="mt-1 flex flex-wrap gap-3">
                      {typeof faceResult.similarity === "number" && <span>Match: <strong>{faceResult.similarity.toFixed(3)}</strong></span>}
                      {typeof faceResult.eye_count === "number" && <span>Eyes: <strong>{faceResult.eye_count}</strong></span>}
                      {typeof faceResult.iris_detected === "boolean" && <span>Iris: <strong>{faceResult.iris_detected ? "Detected ✓" : "Scanning"}</strong></span>}
                    </div>
                  )}
                </div>
              )}
            </div>

            {/* RIGHT SIDE: Email & Password + Live Typing Speed Limit */}
            <form onSubmit={handleLoginSubmit} autoComplete="off" className="space-y-4">
              <div className={`p-3 rounded-lg border flex flex-wrap items-center justify-between gap-2 text-xs ${
                overTime
                  ? "bg-red-50 dark:bg-red-900/20 border-red-300 text-red-700 dark:text-red-300"
                  : "bg-blue-50/60 dark:bg-blue-900/20 border-blue-200 dark:border-blue-800 text-blue-800 dark:text-blue-200"
              }`}>
                <div className="flex items-center gap-1.5 font-medium">
                  <Timer className="w-3.5 h-3.5" />
                  <span>Typing Speed Check (Admin Limit Applied)</span>
                </div>
                <div className="font-mono font-bold">
                  {elapsedSeconds.toFixed(1)}s • {liveWpm.toFixed(1)} WPM
                </div>
              </div>

              <div>
                <label className="block text-xs font-medium mb-1">Work Email</label>
                <input
                  type="email"
                  name="emp_work_email"
                  autoComplete="off"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  onKeyDown={onFieldKeyDown}
                  onKeyUp={onFieldKeyUp}
                  className="input-field"
                  placeholder="Enter your registered email"
                />
              </div>

              <div>
                <label className="block text-xs font-medium mb-1">Password</label>
                <input
                  type="password"
                  name="emp_secret_pass"
                  autoComplete="new-password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  onKeyDown={onFieldKeyDown}
                  onKeyUp={onFieldKeyUp}
                  className="input-field"
                  placeholder="Enter your password"
                />
              </div>

              <div>
                <label className="block text-xs font-medium mb-1">Login Location (DEMO DATA)</label>
                <select value={locationHint} onChange={(e) => setLocationHint(e.target.value)} className="input-field">
                  <option value="auto">Registered City (Auto Match)</option>
                  <option value="hyderabad">Hyderabad HQ — India</option>
                  <option value="hitec_city">HITEC City Plant — India</option>
                  <option value="rgia">RGIA Airport — India</option>
                  <option value="mumbai">Mumbai Remote Gateway — India</option>
                  <option value="london">London Foreign Proxy — UK</option>
                </select>
              </div>

              {typingNote && (
                <div className="text-xs px-3 py-2 rounded-lg bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300">
                  {typingNote}
                </div>
              )}

              <button type="submit" disabled={busy} className="btn-primary w-full py-2.5">
                <KeyRound className="w-4 h-4" />
                {busy ? "Verifying Credentials & Face..." : "Sign In Securely"}
              </button>

              <div className="flex items-start gap-2 text-[11px] text-slate-500">
                <ShieldAlert className="w-3.5 h-3.5 shrink-0 mt-0.5 text-amber-500" />
                <span>
                  After face verification passes, you will enter a 6-digit Email OTP within <strong>30 seconds</strong>.
                </span>
              </div>
            </form>
          </div>
        )}
      </div>
    </div>
  );
};
