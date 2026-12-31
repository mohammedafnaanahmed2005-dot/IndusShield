import React, { createContext, useContext, useEffect, useState } from "react";
import { WS_BASE } from "../services/api";
import { LiveAlert } from "../types";
import { playSecurityAlarm, unlockAudio } from "../utils/alertSound";
import { useAuth } from "./AuthContext";

interface AlertContextValue {
  alerts: LiveAlert[];
  activeBanner: LiveAlert | null;
  soundEnabled: boolean;
  toggleSound: () => void;
  dismissBanner: () => void;
  pushAlert: (alert: Omit<LiveAlert, "id">) => void;
}

const AlertContext = createContext<AlertContextValue>({
  alerts: [],
  activeBanner: null,
  soundEnabled: true,
  toggleSound: () => {},
  dismissBanner: () => {},
  pushAlert: () => {},
});

export const AlertProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { user } = useAuth();
  const [alerts, setAlerts] = useState<LiveAlert[]>([]);
  const [activeBanner, setActiveBanner] = useState<LiveAlert | null>(null);
  const [soundEnabled, setSoundEnabled] = useState(true);

  useEffect(() => {
    const onInteract = () => unlockAudio();
    window.addEventListener("pointerdown", onInteract, { once: true });
    return () => window.removeEventListener("pointerdown", onInteract);
  }, []);

  const pushAlert = (raw: Omit<LiveAlert, "id">) => {
    const a: LiveAlert = { ...raw, id: `${Date.now()}-${Math.random().toString(36).slice(2, 6)}` };
    setAlerts((prev) => [a, ...prev].slice(0, 25));
    if (a.severity === "CRITICAL" || a.severity === "HIGH" || a.severity === "WARNING") {
      setActiveBanner(a);
      if (soundEnabled) {
        playSecurityAlarm(a.severity);
      }
    }
  };

  useEffect(() => {
    if (!user || user.role !== "admin") return;
    let ws: WebSocket | null = null;
    try {
      ws = new WebSocket(`${WS_BASE}/ws/admin/alerts`);
      ws.onmessage = (evt) => {
        try {
          const data = JSON.parse(evt.data);
          pushAlert({
            event_type: data.event_type || "SECURITY_ALERT",
            severity: data.severity || "WARNING",
            employee: data.employee,
            risk_score: data.risk_score,
            message: data.message || "Real-time security event received.",
            timestamp: data.timestamp || new Date().toISOString(),
          });
        } catch {
          // ignore malformed event
        }
      };
    } catch {
      // offline websocket ignored gracefully
    }
    return () => {
      if (ws) ws.close();
    };
  }, [user, soundEnabled]);

  return (
    <AlertContext.Provider
      value={{
        alerts,
        activeBanner,
        soundEnabled,
        toggleSound: () => {
          unlockAudio();
          setSoundEnabled((s) => !s);
        },
        dismissBanner: () => setActiveBanner(null),
        pushAlert,
      }}
    >
      {children}
    </AlertContext.Provider>
  );
};

export const useAlerts = () => useContext(AlertContext);
