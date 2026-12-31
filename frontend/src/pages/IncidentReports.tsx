import React, { useEffect, useState } from "react";
import { Download, FileSpreadsheet, FileText } from "lucide-react";
import { API_BASE, api } from "../services/api";

interface IncidentRow {
  id: string;
  incident_code: string;
  employee_name: string;
  employee_id_ref: string;
  ip_address: string;
  location_label: string;
  incident_type: string;
  severity: string;
  risk_score: number;
  face_result: string;
  otp_status: string;
  action_taken: string;
  review_status: string;
  timestamp: string;
}

export const IncidentReports: React.FC = () => {
  const [rows, setRows] = useState<IncidentRow[]>([]);
  const [severity, setSeverity] = useState("All");

  const load = async () => {
    const { data } = await api.get("/api/admin/security/reports", { params: { severity } });
    setRows(data || []);
  };

  useEffect(() => {
    load();
  }, [severity]);

  const downloadFile = async (format: "csv" | "pdf") => {
    const token = localStorage.getItem("access_token");
    const res = await fetch(`${API_BASE}/api/admin/security/reports/export/${format}`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `security-incidents.${format}`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <select value={severity} onChange={(e) => setSeverity(e.target.value)} className="input-field w-44">
          <option value="All">All Severities</option>
          <option value="HIGH">HIGH</option>
          <option value="CRITICAL">CRITICAL</option>
        </select>
        <div className="flex items-center gap-2">
          <button onClick={() => downloadFile("csv")} className="btn-secondary">
            <FileSpreadsheet className="w-4 h-4 text-emerald-600" /> Export CSV
          </button>
          <button onClick={() => downloadFile("pdf")} className="btn-primary">
            <FileText className="w-4 h-4" /> Export PDF <Download className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      <div className="enterprise-card overflow-x-auto">
        <table className="w-full text-xs">
          <thead className="bg-slate-50 dark:bg-slate-800/70 text-slate-500 uppercase">
            <tr>
              <th className="text-left px-4 py-3">Incident ID</th>
              <th className="text-left px-4 py-3">Employee</th>
              <th className="text-left px-4 py-3">Type</th>
              <th className="text-left px-4 py-3">Severity</th>
              <th className="text-left px-4 py-3">Risk</th>
              <th className="text-left px-4 py-3">Face / OTP</th>
              <th className="text-left px-4 py-3">Action Taken</th>
              <th className="text-left px-4 py-3">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
            {rows.map((r) => (
              <tr key={r.id}>
                <td className="px-4 py-3 font-mono font-semibold text-blue-600 dark:text-blue-400">{r.incident_code}</td>
                <td className="px-4 py-3">
                  <div className="font-medium text-slate-900 dark:text-white">{r.employee_name}</div>
                  <div className="text-slate-500">{r.employee_id_ref}</div>
                </td>
                <td className="px-4 py-3">{r.incident_type.replace(/_/g, " ")}</td>
                <td className="px-4 py-3">
                  <span className={`px-2 py-0.5 rounded-full font-semibold ${
                    r.severity === "CRITICAL" ? "bg-red-100 text-red-700" : "bg-amber-100 text-amber-700"
                  }`}>
                    {r.severity}
                  </span>
                </td>
                <td className="px-4 py-3 font-bold">{r.risk_score}</td>
                <td className="px-4 py-3">
                  <div>Face: {r.face_result}</div>
                  <div className="text-slate-500">OTP: {r.otp_status}</div>
                </td>
                <td className="px-4 py-3">{r.action_taken.replace(/_/g, " ")}</td>
                <td className="px-4 py-3 uppercase font-medium">{r.review_status}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};
