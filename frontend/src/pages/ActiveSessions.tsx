import React, { useEffect, useState } from "react";
import { ShieldBan } from "lucide-react";
import { api } from "../services/api";

interface SessionRow {
  id: string;
  employee_id?: string;
  full_name: string;
  department?: string;
  status: string;
  risk_score: number;
  risk_level: string;
  face_verified: boolean;
  typing_verified: boolean;
  location_label?: string;
  ip_address?: string;
  login_time?: string;
  logout_time?: string | null;
  duration_minutes?: number;
  last_seen_at?: string;
}

function fmt(iso?: string | null): string {
  if (!iso) return "Active";
  try {
    return new Date(iso).toLocaleString();
  } catch {
    return iso;
  }
}

export const ActiveSessions: React.FC = () => {
  const [sessions, setSessions] = useState<SessionRow[]>([]);

  const load = async () => {
    const { data } = await api.get("/api/admin/sessions");
    setSessions(data || []);
  };

  useEffect(() => {
    load();
  }, []);

  const revoke = async (sid: string) => {
    await api.post(`/api/admin/sessions/${sid}/revoke`);
    load();
  };

  return (
    <div className="enterprise-card overflow-x-auto">
      <div className="px-5 py-4 border-b border-slate-200 dark:border-slate-800 font-semibold text-sm">
        User Login & Logout Times (Server-Side Session Control)
      </div>
      <table className="w-full text-xs">
        <thead className="bg-slate-50 dark:bg-slate-800/70 text-slate-500 uppercase">
          <tr>
            <th className="text-left px-4 py-3">User</th>
            <th className="text-left px-4 py-3">Location</th>
            <th className="text-left px-4 py-3">Login Time</th>
            <th className="text-left px-4 py-3">Logout Time</th>
            <th className="text-left px-4 py-3">Duration</th>
            <th className="text-left px-4 py-3">Risk</th>
            <th className="text-left px-4 py-3">Status</th>
            <th className="text-right px-4 py-3">Action</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
          {sessions.map((s) => (
            <tr key={s.id}>
              <td className="px-4 py-3">
                <div className="font-semibold text-slate-900 dark:text-white">{s.full_name}</div>
                <div className="text-slate-500">{s.department} • {s.ip_address}</div>
              </td>
              <td className="px-4 py-3">{s.location_label || "—"}</td>
              <td className="px-4 py-3 font-mono whitespace-nowrap">{fmt(s.login_time)}</td>
              <td className="px-4 py-3 font-mono whitespace-nowrap">{s.logout_time ? fmt(s.logout_time) : <span className="text-emerald-600 font-semibold">Still Active</span>}</td>
              <td className="px-4 py-3 font-mono">{s.duration_minutes ?? 0} min</td>
              <td className="px-4 py-3 font-bold">{s.risk_score} ({s.risk_level})</td>
              <td className="px-4 py-3">
                <span className={`px-2 py-0.5 rounded-full uppercase font-semibold ${
                  s.status === "active" ? "bg-emerald-100 text-emerald-700" :
                  s.status === "suspended" || s.status === "revoked" ? "bg-red-100 text-red-700" :
                  "bg-slate-200 text-slate-700"
                }`}>
                  {s.status}
                </span>
              </td>
              <td className="px-4 py-3 text-right">
                {s.status === "active" && (
                  <button onClick={() => revoke(s.id)} className="btn-secondary py-1 px-2.5 text-xs text-red-600">
                    <ShieldBan className="w-3.5 h-3.5" /> Revoke
                  </button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
};
