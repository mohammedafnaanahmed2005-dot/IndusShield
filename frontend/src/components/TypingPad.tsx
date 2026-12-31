import React, { useEffect, useRef, useState } from "react";
import { Keyboard, RotateCcw, Timer } from "lucide-react";
import { TypingMetrics } from "../types";

const PROMPT_TEXT = "safety first verify machine status before shift";

interface TypingPadProps {
  onComplete: (metrics: TypingMetrics) => void;
  submitLabel?: string;
  targetWpm?: number;
  expectedSeconds?: number;
}

export const TypingPad: React.FC<TypingPadProps> = ({
  onComplete,
  submitLabel = "Analyze Typing Rhythm",
  targetWpm = 45,
  expectedSeconds = 15,
}) => {
  const [value, setValue] = useState("");
  const [elapsedSeconds, setElapsedSeconds] = useState(0);
  const [liveWpm, setLiveWpm] = useState(0);
  const keyDownTimes = useRef<Record<string, number>>({});
  const holdDurations = useRef<number[]>([]);
  const interKeyIntervals = useRef<number[]>([]);
  const lastKeyUp = useRef<number | null>(null);
  const startTime = useRef<number | null>(null);

  useEffect(() => {
    const id = window.setInterval(() => {
      if (startTime.current) {
        const secs = (performance.now() - startTime.current) / 1000;
        setElapsedSeconds(Math.round(secs * 10) / 10);
        const words = Math.max(0, value.trim() ? value.trim().split(/\s+/).length : 0);
        setLiveWpm(secs > 0.4 ? Math.round((words / (secs / 60)) * 10) / 10 : 0);
      }
    }, 200);
    return () => window.clearInterval(id);
  }, [value]);

  const reset = () => {
    setValue("");
    setElapsedSeconds(0);
    setLiveWpm(0);
    keyDownTimes.current = {};
    holdDurations.current = [];
    interKeyIntervals.current = [];
    lastKeyUp.current = null;
    startTime.current = null;
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    const now = performance.now();
    if (!startTime.current) startTime.current = now;
    if (!keyDownTimes.current[e.code]) {
      keyDownTimes.current[e.code] = now;
      if (lastKeyUp.current !== null) {
        const iki = now - lastKeyUp.current;
        if (iki > 5 && iki < 4000) interKeyIntervals.current.push(iki);
      }
    }
  };

  const handleKeyUp = (e: React.KeyboardEvent<HTMLInputElement>) => {
    const now = performance.now();
    const down = keyDownTimes.current[e.code];
    if (down) {
      const hold = now - down;
      if (hold > 5 && hold < 1500) holdDurations.current.push(hold);
      delete keyDownTimes.current[e.code];
    }
    lastKeyUp.current = now;
  };

  const computeAndSubmit = () => {
    const durationSecs = Math.max(
      0.5,
      Math.round((((performance.now() - (startTime.current || performance.now() - 3000)) / 1000)) * 100) / 100
    );
    const elapsedMin = Math.max(0.02, durationSecs / 60);
    const words = Math.max(1, value.trim().split(/\s+/).length);
    const wpm = Math.min(220, Math.round((words / elapsedMin) * 10) / 10);

    const holds = holdDurations.current;
    const ikis = interKeyIntervals.current;
    const avgHold = holds.length ? holds.reduce((a, b) => a + b, 0) / holds.length : 95;
    const avgIki = ikis.length ? ikis.reduce((a, b) => a + b, 0) / ikis.length : 120;
    const variance = ikis.length > 1
      ? Math.sqrt(ikis.reduce((sum, v) => sum + Math.pow(v - avgIki, 2), 0) / ikis.length)
      : 16;
    const pauses = ikis.filter((v) => v > 250);
    const avgPause = pauses.length ? pauses.reduce((a, b) => a + b, 0) / pauses.length : 310;

    onComplete({
      wpm,
      avg_hold_ms: Math.round(avgHold * 10) / 10,
      avg_inter_key_ms: Math.round(avgIki * 10) / 10,
      rhythm_variance: Math.round(variance * 10) / 10,
      avg_pause_ms: Math.round(avgPause * 10) / 10,
      duration_seconds: durationSecs,
    });
  };

  const overTime = elapsedSeconds > expectedSeconds;

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <span className="text-slate-500 dark:text-slate-400">
          Target: <strong>{targetWpm} WPM</strong> • Admin limit: <strong>{expectedSeconds}s</strong>
        </span>
        <div className="flex items-center gap-3 font-mono">
          <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full font-semibold ${
            overTime ? "bg-red-100 text-red-700" : "bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-300"
          }`}>
            <Timer className="w-3.5 h-3.5" /> {elapsedSeconds.toFixed(1)}s / {expectedSeconds}s
          </span>
          <span className="px-2 py-0.5 rounded-full bg-teal-100 text-teal-700 dark:bg-teal-900/30 dark:text-teal-300 font-semibold">
            {liveWpm.toFixed(1)} WPM
          </span>
        </div>
      </div>

      <div className="px-3 py-2 rounded-lg bg-slate-100 dark:bg-slate-800 font-mono text-xs text-slate-700 dark:text-slate-300 select-none">
        {PROMPT_TEXT}
      </div>
      <input
        type="text"
        value={value}
        onChange={(e) => setValue(e.target.value)}
        onKeyDown={handleKeyDown}
        onKeyUp={handleKeyUp}
        placeholder="Type the phrase naturally (timer starts on first keystroke)..."
        className="input-field font-mono"
      />
      <div className="flex items-center gap-2">
        <button
          type="button"
          onClick={computeAndSubmit}
          disabled={value.trim().length < 6}
          className="btn-primary"
        >
          <Keyboard className="w-4 h-4" /> {submitLabel}
        </button>
        <button type="button" onClick={reset} className="btn-secondary">
          <RotateCcw className="w-4 h-4" /> Reset
        </button>
      </div>
    </div>
  );
};
