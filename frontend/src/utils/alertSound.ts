let sharedCtx: AudioContext | null = null;

function getAudioContext(): AudioContext | null {
  try {
    const AudioCtx =
      window.AudioContext ||
      (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
    if (!AudioCtx) return null;
    if (!sharedCtx) {
      sharedCtx = new AudioCtx();
    }
    if (sharedCtx.state === "suspended") {
      sharedCtx.resume().catch(() => {});
    }
    return sharedCtx;
  } catch {
    return null;
  }
}

export function unlockAudio(): void {
  getAudioContext();
}

export function playSecurityAlarm(level: "CRITICAL" | "HIGH" | "WARNING" = "CRITICAL"): void {
  const ctx = getAudioContext();
  if (!ctx) return;
  try {
    const pattern =
      level === "CRITICAL"
        ? [
            { freq: 980, start: 0.0, dur: 0.22 },
            { freq: 580, start: 0.24, dur: 0.22 },
            { freq: 980, start: 0.48, dur: 0.22 },
            { freq: 580, start: 0.72, dur: 0.22 },
            { freq: 980, start: 0.96, dur: 0.25 },
            { freq: 580, start: 1.24, dur: 0.28 },
          ]
        : level === "HIGH"
        ? [
            { freq: 840, start: 0.0, dur: 0.20 },
            { freq: 640, start: 0.24, dur: 0.20 },
            { freq: 840, start: 0.48, dur: 0.22 },
          ]
        : [{ freq: 540, start: 0.0, dur: 0.20 }];

    const peakGain = level === "CRITICAL" ? 0.45 : level === "HIGH" ? 0.30 : 0.20;
    const base = ctx.currentTime;
    for (const beep of pattern) {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = level === "CRITICAL" ? "sawtooth" : "triangle";
      osc.frequency.setValueAtTime(beep.freq, base + beep.start);
      gain.gain.setValueAtTime(0.001, base + beep.start);
      gain.gain.exponentialRampToValueAtTime(peakGain, base + beep.start + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.001, base + beep.start + beep.dur);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(base + beep.start);
      osc.stop(base + beep.start + beep.dur + 0.02);
    }
  } catch {
    // Audio playback blocked by browser policy
  }
}

export function playValidChime(): void {
  const ctx = getAudioContext();
  if (!ctx) return;
  try {
    // Pleasant ascending green-confirmation chime (C5 -> E5 -> G5)
    const notes = [
      { freq: 523.25, start: 0.0, dur: 0.14 },
      { freq: 659.25, start: 0.12, dur: 0.14 },
      { freq: 783.99, start: 0.24, dur: 0.26 },
    ];
    const base = ctx.currentTime;
    for (const n of notes) {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = "sine";
      osc.frequency.setValueAtTime(n.freq, base + n.start);
      gain.gain.setValueAtTime(0.001, base + n.start);
      gain.gain.exponentialRampToValueAtTime(0.14, base + n.start + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.001, base + n.start + n.dur);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(base + n.start);
      osc.stop(base + n.start + n.dur + 0.02);
    }
  } catch {
    // ignore
  }
}

export function playCountdownTick(): void {
  const ctx = getAudioContext();
  if (!ctx) return;
  try {
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = "sine";
    osc.frequency.setValueAtTime(1040, ctx.currentTime);
    gain.gain.setValueAtTime(0.09, ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.07);
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start();
    osc.stop(ctx.currentTime + 0.08);
  } catch {
    // ignore
  }
}
