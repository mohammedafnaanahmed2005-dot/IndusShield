import React, { useEffect, useState } from "react";
import {
  Activity,
  AlertOctagon,
  CheckCircle2,
  Download,
  FileSpreadsheet,
  ShieldAlert,
  ShieldBan,
  TrendingUp,
  UserX,
  Users,
} from "lucide-react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Plotly3DChart } from "../charts/Plotly3DChart";
import { api } from "../services/api";

interface OverviewData {
  is_demo_data: boolean;
  kpis: Record<string, number>;
  daily_trends: Array<{ date: string; success: number; failed: number; incidents: number; avg_risk: number }>;
  weekly_logins?: Array<{ period: string; logins: number }>;
  monthly_logins?: Array<{ period: string; logins: number }>;
  yearly_logins?: Array<{ period: string; logins: number }>;
  risk_distribution: Array<{ name: string; value: number; color: string }>;
  dept_stats: Array<{ department: string; events: number }>;
  event_breakdown: Array<{ type: string; count: number }>;
  location_stats: Array<{ status: string; count: number }>;
  otp_stats: Array<{ status: string; count: number }>;
  scatter_3d: Array<{
    face_similarity: number;
    typing_anomaly: number;
    location_anomaly: number;
    risk_score: number;
    severity: string;
    department: string;
    event_type: string;
    timestamp: string;
  }>;
  behavior_3d: Array<{
    employee: string;
    department: string;
    wpm: number;
    rhythm_variance: number;
    face_confidence: number;
  }>;
  login_logout_history?: Array<{
    id: string;
    user_name: string;
    email: string;
    employee_id: string;
    department: string;
    date: string;
    day: string;
    login_time: string;
    login_iso?: string;
    logout_time: string;
    logout_iso?: string | null;
    duration_minutes: number;
    location: string;
    risk_score: number;
    status: string;
  }>;
  logins_by_location?: Array<{ location: string; logins: number }>;
}

function fmtLocalTime(iso?: string | null, fallback?: string): string {
  if (!iso) return fallback || "—";
  try {
    return new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
  } catch {
    return fallback || iso;
  }
}

function fmtLocalDate(iso?: string | null, fallback?: string): string {
  if (!iso) return fallback || "—";
  try {
    return new Date(iso).toLocaleDateString();
  } catch {
    return fallback || iso;
  }
}

const SEV_COLOR: Record<string, string> = {
  INFO: "#10B981",
  WARNING: "#F59E0B",
  HIGH: "#F97316",
  CRITICAL: "#EF4444",
};

export const AdminDashboard: React.FC = () => {
  const [data, setData] = useState<OverviewData | null>(null);
  const [department, setDepartment] = useState("All");
  const [severity, setSeverity] = useState("All");
  const [timeframe, setTimeframe] = useState<"daily" | "weekly" | "monthly" | "yearly">("daily");
  const [loading, setLoading] = useState(true);

  const load = async () => {
    setLoading(true);
    try {
      const { data: res } = await api.get("/api/admin/analytics/overview", {
        params: { department, severity },
      });
      setData(res);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [department, severity]);

  if (loading && !data) {
    return (
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        {Array.from({ length: 8 }).map((_, i) => (
          <div key={i} className="enterprise-card h-28 animate-pulse bg-slate-100 dark:bg-slate-800/50" />
        ))}
      </div>
    );
  }

  if (!data) return <div className="text-sm text-red-500">Failed to load SOC analytics.</div>;

  const k = data.kpis;
  const kpiCards = [
    { label: "Registered Employees", value: k.total_employees, icon: Users, color: "text-blue-600 bg-blue-50 dark:bg-blue-900/30" },
    { label: "Active Sessions", value: k.active_sessions, icon: Activity, color: "text-teal-600 bg-teal-50 dark:bg-teal-900/30" },
    { label: "Successful Auths", value: k.successful_auths, icon: CheckCircle2, color: "text-emerald-600 bg-emerald-50 dark:bg-emerald-900/30" },
    { label: "Failed Logins", value: k.failed_logins, icon: UserX, color: "text-amber-600 bg-amber-50 dark:bg-amber-900/30" },
    { label: "Suspicious Activities", value: k.suspicious_activities, icon: ShieldAlert, color: "text-orange-600 bg-orange-50 dark:bg-orange-900/30" },
    { label: "Blocked Sessions", value: k.blocked_sessions, icon: ShieldBan, color: "text-red-600 bg-red-50 dark:bg-red-900/30" },
    { label: "Average Risk Score", value: `${k.avg_risk_score}`, icon: TrendingUp, color: "text-indigo-600 bg-indigo-50 dark:bg-indigo-900/30" },
    { label: "Critical Incidents", value: k.critical_incidents, icon: AlertOctagon, color: "text-rose-600 bg-rose-50 dark:bg-rose-900/30" },
  ];

  const risk3dPoints = data.scatter_3d.map((p) => ({
    x: p.face_similarity,
    y: p.typing_anomaly,
    z: p.location_anomaly,
    color: SEV_COLOR[p.severity] || "#2563EB",
    label: `${p.event_type} (${p.department}) • Risk ${p.risk_score}`,
    group: p.severity,
  }));

  const exportLoginSheetCsv = () => {
    const rows = data?.login_logout_history || [];
    const header = ["User", "Email", "Date", "Day", "Location", "Login Time", "Logout Time", "Duration (min)", "Status"];
    const lines = [
      header.join(","),
      ...rows.map((r) =>
        [
          `"${(r.user_name || "").replace(/"/g, '""')}"`,
          `"${(r.email || "").replace(/"/g, '""')}"`,
          `"${fmtLocalDate(r.login_iso, r.date)}"`,
          `"${r.day}"`,
          `"${(r.location || "").replace(/"/g, '""')}"`,
          `"${fmtLocalTime(r.login_iso, r.login_time)}"`,
          `"${r.logout_iso ? fmtLocalTime(r.logout_iso, r.logout_time) : r.logout_time}"`,
          r.duration_minutes,
          r.status,
        ].join(",")
      ),
    ];
    const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "login-logout-sheet.csv";
    a.click();
    URL.revokeObjectURL(url);
  };

  const behavior3dPoints = data.behavior_3d.map((b) => ({
    x: b.wpm,
    y: b.rhythm_variance,
    z: b.face_confidence,
    color: "#0D9488",
    label: `${b.employee} (${b.department})`,
    group: b.department,
  }));

  return (
    <div className="space-y-6">
      {/* Header & Filters */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <span className="text-xs font-semibold px-2.5 py-1 rounded-full bg-amber-100 text-amber-800 dark:bg-amber-900/30 dark:text-amber-300">
            DEMO DATA INCLUDED
          </span>
          <span className="text-xs text-slate-500">Live telemetry from PostgreSQL / SQLAlchemy + Risk Engine</span>
        </div>
        <div className="flex items-center gap-2">
          <select value={department} onChange={(e) => setDepartment(e.target.value)} className="input-field w-44 py-1.5">
            <option value="All">All Departments</option>
            <option value="Production">Production</option>
            <option value="Maintenance">Maintenance</option>
            <option value="Quality Control">Quality Control</option>
            <option value="Inventory">Inventory</option>
            <option value="IT Security">IT Security</option>
          </select>
          <select value={severity} onChange={(e) => setSeverity(e.target.value)} className="input-field w-36 py-1.5">
            <option value="All">All Severities</option>
            <option value="INFO">INFO</option>
            <option value="WARNING">WARNING</option>
            <option value="HIGH">HIGH</option>
            <option value="CRITICAL">CRITICAL</option>
          </select>
        </div>
      </div>

      {/* 8 KPI Cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        {kpiCards.map((card) => {
          const Icon = card.icon;
          return (
            <div key={card.label} className="enterprise-card p-5 flex items-center justify-between">
              <div>
                <div className="text-xs font-medium text-slate-500 dark:text-slate-400">{card.label}</div>
                <div className="text-2xl font-bold text-slate-900 dark:text-white mt-1">{card.value}</div>
              </div>
              <div className={`w-11 h-11 rounded-xl flex items-center justify-center ${card.color}`}>
                <Icon className="w-5 h-5" />
              </div>
            </div>
          );
        })}
      </div>

      {/* Row 1: Daily / Weekly / Monthly / Yearly Logins + Risk Distribution */}
      <div className="grid lg:grid-cols-3 gap-6">
        <div className="enterprise-card p-5 lg:col-span-2">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
            <h2 className="text-sm font-semibold">
              Number of User Logins ({timeframe.charAt(0).toUpperCase() + timeframe.slice(1)})
            </h2>
            <div className="flex items-center gap-1.5">
              {(["daily", "weekly", "monthly", "yearly"] as const).map((tf) => (
                <button
                  key={tf}
                  onClick={() => setTimeframe(tf)}
                  className={`px-2.5 py-1 rounded-md text-xs font-medium capitalize transition ${
                    timeframe === tf
                      ? "bg-blue-600 text-white"
                      : "bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300"
                  }`}
                >
                  {tf}
                </button>
              ))}
            </div>
          </div>

          {timeframe === "daily" ? (
            <ResponsiveContainer width="100%" height={280}>
              <AreaChart data={data.daily_trends}>
                <CartesianGrid strokeDasharray="3 3" strokeOpacity={0.2} />
                <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend />
                <Area type="monotone" dataKey="success" name="Success Logins" stroke="#10B981" fill="#10B981" fillOpacity={0.18} />
                <Area type="monotone" dataKey="failed" name="Failed" stroke="#EF4444" fill="#EF4444" fillOpacity={0.18} />
                <Area type="monotone" dataKey="incidents" name="Incidents" stroke="#F59E0B" fill="#F59E0B" fillOpacity={0.15} />
              </AreaChart>
            </ResponsiveContainer>
          ) : (
            <ResponsiveContainer width="100%" height={280}>
              <BarChart
                data={
                  timeframe === "weekly"
                    ? data.weekly_logins || []
                    : timeframe === "monthly"
                    ? data.monthly_logins || []
                    : data.yearly_logins || []
                }
              >
                <CartesianGrid strokeDasharray="3 3" strokeOpacity={0.2} />
                <XAxis dataKey="period" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="logins" name="User Logins" fill="#2563EB" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          )}
        </div>

        <div className="enterprise-card p-5">
          <h2 className="text-sm font-semibold mb-4">Risk-Level Distribution</h2>
          <ResponsiveContainer width="100%" height={280}>
            <PieChart>
              <Pie data={data.risk_distribution} dataKey="value" nameKey="name" innerRadius={58} outerRadius={90} paddingAngle={3}>
                {data.risk_distribution.map((entry, idx) => (
                  <Cell key={idx} fill={entry.color} />
                ))}
              </Pie>
              <Tooltip />
              <Legend wrapperStyle={{ fontSize: 11 }} />
            </PieChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Row 2: 3D Plotly.js Visualizations */}
      <div className="grid lg:grid-cols-2 gap-6">
        <div className="enterprise-card p-5">
          <Plotly3DChart
            title="3D Risk Analysis Scatter (Face × Typing × Location)"
            xLabel="Face Similarity"
            yLabel="Typing Anomaly"
            zLabel="Location Anomaly"
            points={risk3dPoints}
          />
        </div>
        <div className="enterprise-card p-5">
          <Plotly3DChart
            title="3D Employee Behaviour Analysis (WPM × Rhythm × Face Quality)"
            xLabel="Baseline WPM"
            yLabel="Rhythm Variance"
            zLabel="Face Quality"
            points={behavior3dPoints}
          />
        </div>
      </div>

      {/* Row 3: Department Events + Event Types + Location Risk */}
      <div className="grid lg:grid-cols-3 gap-6">
        <div className="enterprise-card p-5">
          <h2 className="text-sm font-semibold mb-4">Department-wise Security Events</h2>
          <ResponsiveContainer width="100%" height={240}>
            <BarChart data={data.dept_stats}>
              <CartesianGrid strokeDasharray="3 3" strokeOpacity={0.2} />
              <XAxis dataKey="department" tick={{ fontSize: 10 }} />
              <YAxis tick={{ fontSize: 11 }} />
              <Tooltip />
              <Bar dataKey="events" fill="#2563EB" radius={[6, 6, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>

        <div className="enterprise-card p-5">
          <h2 className="text-sm font-semibold mb-4">Security Event Breakdown</h2>
          <ResponsiveContainer width="100%" height={240}>
            <BarChart data={data.event_breakdown} layout="vertical">
              <CartesianGrid strokeDasharray="3 3" strokeOpacity={0.2} />
              <XAxis type="number" tick={{ fontSize: 11 }} />
              <YAxis type="category" dataKey="type" width={115} tick={{ fontSize: 10 }} />
              <Tooltip />
              <Bar dataKey="count" fill="#0D9488" radius={[0, 6, 6, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>

        <div className="enterprise-card p-5">
          <h2 className="text-sm font-semibold mb-4">User Logins by Location</h2>
          <ResponsiveContainer width="100%" height={240}>
            <BarChart data={data.logins_by_location || []}>
              <CartesianGrid strokeDasharray="3 3" strokeOpacity={0.2} />
              <XAxis dataKey="location" tick={{ fontSize: 10 }} />
              <YAxis tick={{ fontSize: 11 }} />
              <Tooltip />
              <Bar dataKey="logins" fill="#2563EB" radius={[6, 6, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Row 4: User Login & Logout History Table + Export Sheet */}
      <div className="enterprise-card overflow-x-auto">
        <div className="px-5 py-4 border-b border-slate-200 dark:border-slate-800 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-sm font-semibold">User Login & Logout Activity Log (Time, Location, Date & Day)</h2>
            <span className="text-xs text-slate-500">Showing {data.login_logout_history?.length ?? 0} sessions & blocked attempts</span>
          </div>
          <button onClick={exportLoginSheetCsv} className="btn-secondary py-1.5 px-3 text-xs">
            <FileSpreadsheet className="w-4 h-4 text-emerald-600" /> Export Sheet (CSV) <Download className="w-3.5 h-3.5" />
          </button>
        </div>
        <table className="w-full text-xs">
          <thead className="bg-slate-50 dark:bg-slate-800/70 text-slate-500 uppercase">
            <tr>
              <th className="text-left px-4 py-3">User</th>
              <th className="text-left px-4 py-3">Date</th>
              <th className="text-left px-4 py-3">Day</th>
              <th className="text-left px-4 py-3">Location</th>
              <th className="text-left px-4 py-3">Login Time</th>
              <th className="text-left px-4 py-3">Logout Time</th>
              <th className="text-left px-4 py-3">Duration</th>
              <th className="text-left px-4 py-3">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
            {(data.login_logout_history || []).map((row) => (
              <tr key={row.id} className="hover:bg-slate-50/70 dark:hover:bg-slate-800/40">
                <td className="px-4 py-2.5">
                  <div className="font-semibold text-slate-900 dark:text-white">{row.user_name}</div>
                  <div className="text-slate-500">{row.email}</div>
                </td>
                <td className="px-4 py-2.5 font-mono whitespace-nowrap">{fmtLocalDate(row.login_iso, row.date)}</td>
                <td className="px-4 py-2.5 font-medium">{row.day}</td>
                <td className="px-4 py-2.5">{row.location || "—"}</td>
                <td className="px-4 py-2.5 font-mono whitespace-nowrap">{fmtLocalTime(row.login_iso, row.login_time)}</td>
                <td className="px-4 py-2.5 font-mono whitespace-nowrap">
                  {row.logout_time === "Still Active" ? (
                    <span className="text-emerald-600 font-semibold">Still Active</span>
                  ) : row.logout_time === "Denied" ? (
                    <span className="text-red-600 font-semibold">Denied</span>
                  ) : (
                    fmtLocalTime(row.logout_iso, row.logout_time)
                  )}
                </td>
                <td className="px-4 py-2.5 font-mono">{row.duration_minutes} min</td>
                <td className="px-4 py-2.5">
                  <span className={`px-2 py-0.5 rounded-full uppercase font-semibold ${
                    row.status === "active"
                      ? "bg-emerald-100 text-emerald-700"
                      : row.status === "suspended" || row.status === "revoked" || row.status === "rejected" || row.status === "blocked"
                      ? "bg-red-100 text-red-700"
                      : "bg-slate-200 text-slate-700 dark:bg-slate-700 dark:text-slate-300"
                  }`}>
                    {row.status}
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};
