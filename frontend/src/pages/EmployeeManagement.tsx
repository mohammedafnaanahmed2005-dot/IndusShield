import React, { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Camera, CheckCircle2, MapPin, Plus, Search, Trash2, UserX, X } from "lucide-react";
import { WebcamCapture } from "../components/WebcamCapture";
import { api } from "../services/api";
import { FaceOverlayData } from "../types";
import { playSecurityAlarm, playValidChime, unlockAudio } from "../utils/alertSound";

interface EmployeeRow {
  id: string;
  employee_id: string;
  full_name: string;
  email: string;
  department: string;
  designation: string;
  city?: string;
  status: string;
  biometric_consent: boolean;
  has_face_profile: boolean;
  has_typing_profile: boolean;
  baseline_wpm?: number;
  expected_typing_seconds?: number;
  face_quality?: number;
}

function formatApiError(err: unknown, fallback: string): string {
  const detail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((item) => {
        if (typeof item === "string") return item;
        if (item && typeof item === "object" && "msg" in item) {
          return String((item as { msg: unknown }).msg);
        }
        return JSON.stringify(item);
      })
      .join(" | ");
  }
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

export const EmployeeManagement: React.FC = () => {
  const [params] = useSearchParams();
  const [employees, setEmployees] = useState<EmployeeRow[]>([]);
  const [search, setSearch] = useState(params.get("q") || "");
  const [department, setDepartment] = useState("All");
  const [loading, setLoading] = useState(false);
  const [showCreate, setShowCreate] = useState(false);
  const [enrollTarget, setEnrollTarget] = useState<EmployeeRow | null>(null);
  const [enrollOverlay, setEnrollOverlay] = useState<FaceOverlayData | null>(null);
  const [enrollMsg, setEnrollMsg] = useState<{ text: string; type: "success" | "error" } | null>(null);
  const [feedback, setFeedback] = useState<{ text: string; type: "success" | "error" } | null>(null);
  const [pendingFace, setPendingFace] = useState<{ base64: string; method: "webcam" | "upload" } | null>(null);
  const [busy, setBusy] = useState(false);

  const [form, setForm] = useState({
    employee_id: "",
    full_name: "",
    email: "",
    department: "Production",
    designation: "Operator",
    city: "Hyderabad",
    password: "TempPassword@123",
    biometric_consent: true,
    baseline_wpm: 45,
    expected_typing_seconds: 15,
  });

  const load = async () => {
    setLoading(true);
    try {
      const { data } = await api.get("/api/admin/employees", {
        params: { search: search || undefined, department },
      });
      setEmployees(Array.isArray(data?.items) ? data.items : []);
    } catch (err) {
      setFeedback({ text: formatApiError(err, "Failed to load employees."), type: "error" });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [department]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setFeedback(null);
    setBusy(true);
    try {
      const { data: created } = await api.post("/api/admin/employees", form);
      let faceNote = "";
      if (pendingFace && created?.id) {
        try {
          const { data: faceRes } = await api.post(`/api/admin/employees/${created.id}/face/enroll`, {
            image_base64: pendingFace.base64,
            method: pendingFace.method,
            consent_confirmed: true,
          });
          faceNote = ` Face & iris enrolled (quality ${faceRes.quality?.quality_score ?? "--"}%, ${faceRes.eye_count ?? 0} eye(s)).`;
        } catch (faceErr) {
          faceNote = ` Employee created, but face enrollment failed: ${formatApiError(faceErr, "Try enrolling via Face button.")}`;
        }
      }
      setShowCreate(false);
      setPendingFace(null);
      setForm({
        ...form,
        employee_id: "",
        full_name: "",
        email: "",
      });
      setFeedback({
        text: `Employee ${created.full_name} (${created.employee_id}) registered in ${created.city || form.city} — added to Location Map!${faceNote}`,
        type: "success",
      });
      playValidChime();
      await load();
    } catch (err) {
      playSecurityAlarm("WARNING");
      setFeedback({ text: formatApiError(err, "Registration failed. Check all fields."), type: "error" });
    } finally {
      setBusy(false);
    }
  };

  const handleFaceEnroll = async (base64Image: string, method: "webcam" | "upload") => {
    if (!enrollTarget) return;
    setEnrollMsg(null);
    setBusy(true);
    try {
      const { data } = await api.post(`/api/admin/employees/${enrollTarget.id}/face/enroll`, {
        image_base64: base64Image,
        method,
        consent_confirmed: true,
      });
      setEnrollOverlay({
        bbox: data.bbox,
        eyes: data.eyes,
        iris_points: data.iris_points,
        frame_size: data.frame_size,
        status: "match",
      });
      const msg = `Face & iris template encrypted and saved for ${enrollTarget.full_name} (quality ${data.quality?.quality_score ?? "--"}%, ${data.eye_count ?? 0} eye(s)).`;
      setEnrollMsg({ text: msg, type: "success" });
      setFeedback({ text: msg, type: "success" });
      playValidChime();
      await load();
    } catch (err) {
      playSecurityAlarm("CRITICAL");
      const msg = formatApiError(err, "Face enrollment failed. Ensure exactly one clear face is visible.");
      setEnrollMsg({ text: msg, type: "error" });
    } finally {
      setBusy(false);
    }
  };

  const handlePendingPhotoFile = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result === "string") {
        setPendingFace({ base64: reader.result, method: "upload" });
      }
    };
    reader.readAsDataURL(file);
  };

  const toggleStatus = async (emp: EmployeeRow) => {
    const next = emp.status === "active" ? "inactive" : "active";
    try {
      await api.patch(`/api/admin/employees/${emp.id}/status`, { status: next });
      setFeedback({
        text: `${emp.full_name} is now ${next.toUpperCase()}.`,
        type: "success",
      });
      await load();
    } catch (err) {
      setFeedback({ text: formatApiError(err, "Status update failed."), type: "error" });
    }
  };

  const deleteEmployeePermanently = async (emp: EmployeeRow) => {
    if (!window.confirm(`Permanently delete ${emp.full_name} (${emp.email})? This cannot be undone.`)) {
      return;
    }
    try {
      await api.delete(`/api/admin/employees/${emp.id}`);
      playValidChime();
      setFeedback({
        text: `${emp.full_name} (${emp.email}) was permanently deleted.`,
        type: "success",
      });
      await load();
    } catch (err) {
      playSecurityAlarm("WARNING");
      setFeedback({ text: formatApiError(err, "Failed to delete employee permanently."), type: "error" });
    }
  };

  const deleteBiometrics = async (emp: EmployeeRow) => {
    try {
      await api.delete(`/api/admin/employees/${emp.id}/face`);
      setFeedback({ text: `Deleted biometric templates for ${emp.full_name}.`, type: "success" });
      await load();
    } catch (err) {
      setFeedback({ text: formatApiError(err, "Failed to delete biometric templates."), type: "error" });
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <div className="relative">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && load()}
              placeholder="Search name, ID, email..."
              className="input-field pl-9 w-60"
            />
          </div>
          <select value={department} onChange={(e) => setDepartment(e.target.value)} className="input-field w-44">
            <option value="All">All Departments</option>
            <option value="Production">Production</option>
            <option value="Maintenance">Maintenance</option>
            <option value="Quality Control">Quality Control</option>
            <option value="Inventory">Inventory</option>
            <option value="IT Security">IT Security</option>
          </select>
          <button onClick={load} className="btn-secondary">Filter</button>
        </div>

        <button
          onClick={() => {
            setPendingFace(null);
            setShowCreate(true);
          }}
          className="btn-primary"
        >
          <Plus className="w-4 h-4" /> Register Employee
        </button>
      </div>

      {feedback && (
        <div
          className={`text-xs px-4 py-3 rounded-lg border flex items-center justify-between gap-3 ${
            feedback.type === "success"
              ? "bg-emerald-50 dark:bg-emerald-900/25 border-emerald-300 dark:border-emerald-800 text-emerald-800 dark:text-emerald-200 font-medium"
              : "bg-red-50 dark:bg-red-900/25 border-red-300 dark:border-red-800 text-red-700 dark:text-red-300"
          }`}
        >
          <span>{feedback.text}</span>
          <button onClick={() => setFeedback(null)} className="shrink-0 opacity-70 hover:opacity-100">
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      )}

      <div className="enterprise-card overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-slate-50 dark:bg-slate-800/70 text-xs text-slate-500 uppercase">
            <tr>
              <th className="text-left px-4 py-3">Employee</th>
              <th className="text-left px-4 py-3">Department</th>
              <th className="text-left px-4 py-3">Face Template</th>
              <th className="text-left px-4 py-3">Typing Limit</th>
              <th className="text-left px-4 py-3">Status</th>
              <th className="text-right px-4 py-3">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
            {loading ? (
              <tr>
                <td colSpan={6} className="px-4 py-8 text-center text-xs text-slate-500">
                  Loading employees...
                </td>
              </tr>
            ) : employees.length === 0 ? (
              <tr>
                <td colSpan={6} className="px-4 py-10 text-center text-xs text-slate-500">
                  No employees registered yet. Click <strong>Register Employee</strong> above to add your first employee and enroll their face & typing speed limit.
                </td>
              </tr>
            ) : (
              employees.map((emp) => (
                <tr key={emp.id} className="hover:bg-slate-50/70 dark:hover:bg-slate-800/40">
                  <td className="px-4 py-3">
                    <div className="font-semibold text-slate-900 dark:text-white">{emp.full_name}</div>
                    <div className="text-xs text-slate-500">{emp.employee_id} • {emp.email}</div>
                  </td>
                  <td className="px-4 py-3">
                    <div className="text-slate-800 dark:text-slate-200">{emp.department}</div>
                    <div className="text-xs text-slate-500 flex items-center gap-1">
                      <span>{emp.designation}</span>
                      {emp.city && (
                        <span className="inline-flex items-center gap-0.5 text-blue-600 dark:text-blue-400">
                          • <MapPin className="w-3 h-3" /> {emp.city}
                        </span>
                      )}
                    </div>
                  </td>
                  <td className="px-4 py-3 text-xs">
                    {emp.has_face_profile ? (
                      <span className="inline-flex items-center gap-1 text-emerald-600 font-medium">
                        <CheckCircle2 className="w-3.5 h-3.5" /> Enrolled ({emp.face_quality ?? "--"}%)
                      </span>
                    ) : (
                      <button
                        onClick={() => {
                          setEnrollOverlay(null);
                          setEnrollMsg(null);
                          setEnrollTarget(emp);
                        }}
                        className="text-amber-600 hover:underline font-medium"
                      >
                        Not enrolled — Click to upload
                      </button>
                    )}
                  </td>
                  <td className="px-4 py-3 text-xs font-mono">
                    {emp.baseline_wpm ?? 45} WPM / {emp.expected_typing_seconds ?? 15}s
                  </td>
                  <td className="px-4 py-3">
                    <span
                      className={`text-xs font-semibold px-2 py-0.5 rounded-full ${
                        emp.status === "active"
                          ? "bg-emerald-100 text-emerald-700 dark:bg-emerald-900/30 dark:text-emerald-300"
                          : "bg-slate-200 text-slate-600 dark:bg-slate-700 dark:text-slate-300"
                      }`}
                    >
                      {emp.status}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-right space-x-1.5 whitespace-nowrap">
                    <button
                      onClick={() => {
                        setEnrollOverlay(null);
                        setEnrollMsg(null);
                        setEnrollTarget(emp);
                      }}
                      className="btn-secondary py-1 px-2.5 text-xs"
                    >
                      <Camera className="w-3.5 h-3.5" /> Enroll Face
                    </button>
                    <button
                      onClick={() => toggleStatus(emp)}
                      className="btn-secondary py-1 px-2.5 text-xs"
                      title={emp.status === "active" ? "Deactivate user" : "Activate user"}
                    >
                      <UserX className="w-3.5 h-3.5" /> {emp.status === "active" ? "Deactivate" : "Activate"}
                    </button>
                    <button
                      onClick={() => deleteEmployeePermanently(emp)}
                      className="btn-secondary py-1 px-2.5 text-xs text-red-600 border-red-200 hover:bg-red-50 dark:hover:bg-red-950/30"
                      title="Delete user permanently"
                    >
                      <Trash2 className="w-3.5 h-3.5" /> Delete
                    </button>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {/* Create Employee Modal (with inline Face Photo Upload option) */}
      {showCreate && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center p-4 z-50">
          <div className="enterprise-card p-6 w-full max-w-lg max-h-[92vh] overflow-y-auto">
            <div className="flex items-center justify-between mb-4">
              <h2 className="font-bold text-base">Register New Employee</h2>
              <button onClick={() => setShowCreate(false)}><X className="w-4 h-4" /></button>
            </div>
            <form onSubmit={handleCreate} className="space-y-3">
              <div className="grid grid-cols-2 gap-3">
                <input required placeholder="Employee ID (EMP-2001)" value={form.employee_id} onChange={(e) => setForm({ ...form, employee_id: e.target.value })} className="input-field" />
                <input required placeholder="Full Name" value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} className="input-field" />
              </div>
              <input required type="email" placeholder="Work Email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} className="input-field" />
              <div className="grid grid-cols-2 gap-3">
                <select value={form.department} onChange={(e) => setForm({ ...form, department: e.target.value })} className="input-field">
                  <option>Production</option>
                  <option>Maintenance</option>
                  <option>Quality Control</option>
                  <option>Inventory</option>
                  <option>IT Security</option>
                </select>
                <input required placeholder="Designation" value={form.designation} onChange={(e) => setForm({ ...form, designation: e.target.value })} className="input-field" />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <input required minLength={8} type="password" placeholder="Password (min 8 chars)" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} className="input-field" />
                <div>
                  <input
                    required
                    list="city-presets"
                    placeholder="City (e.g. Hyderabad)"
                    value={form.city}
                    onChange={(e) => setForm({ ...form, city: e.target.value })}
                    className="input-field"
                  />
                  <datalist id="city-presets">
                    <option value="Hyderabad" />
                    <option value="HITEC City" />
                    <option value="Secunderabad" />
                    <option value="Warangal" />
                    <option value="Visakhapatnam" />
                    <option value="Vijayawada" />
                    <option value="Bengaluru" />
                    <option value="Mumbai" />
                    <option value="Chennai" />
                    <option value="New Delhi" />
                    <option value="Pune" />
                    <option value="Kolkata" />
                    <option value="Ahmedabad" />
                    <option value="London" />
                  </datalist>
                </div>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-[11px] text-slate-500 mb-1">Typing Speed (WPM)</label>
                  <input type="number" min={5} max={250} value={form.baseline_wpm} onChange={(e) => setForm({ ...form, baseline_wpm: Number(e.target.value) })} className="input-field" />
                </div>
                <div>
                  <label className="block text-[11px] text-slate-500 mb-1">Allowed Time (Seconds)</label>
                  <input type="number" min={2} max={180} value={form.expected_typing_seconds} onChange={(e) => setForm({ ...form, expected_typing_seconds: Number(e.target.value) })} className="input-field" />
                </div>
              </div>

              {/* Open Webcam OR Upload Photo right during registration */}
              <div className="p-3 rounded-lg border border-dashed border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-800/40 space-y-2">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-medium text-slate-800 dark:text-slate-200">
                    Capture Face via Webcam or Upload Photo
                  </span>
                  {pendingFace && (
                    <span className="inline-flex items-center gap-1 text-emerald-600 font-semibold">
                      <CheckCircle2 className="w-3.5 h-3.5" /> Ready to enroll
                    </span>
                  )}
                </div>
                <WebcamCapture
                  compact
                  buttonLabel="Capture Employee Face"
                  onCapture={(base64, method) => {
                    unlockAudio();
                    setPendingFace({ base64, method });
                    playValidChime();
                  }}
                />
              </div>

              <label className="flex items-center gap-2 text-xs text-slate-600 dark:text-slate-300">
                <input type="checkbox" checked={form.biometric_consent} onChange={(e) => setForm({ ...form, biometric_consent: e.target.checked })} />
                Employee biometric enrollment consent confirmed
              </label>
              <div className="flex justify-end gap-2 pt-2">
                <button type="button" onClick={() => setShowCreate(false)} className="btn-secondary">Cancel</button>
                <button type="submit" disabled={busy} className="btn-primary">
                  {busy ? "Registering..." : "Register Employee"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Face Enrollment Modal */}
      {enrollTarget && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center p-4 z-50">
          <div className="enterprise-card p-6 w-full max-w-lg space-y-4">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="font-bold text-base">Enroll Face & Iris Template</h2>
                <p className="text-xs text-slate-500">
                  {enrollTarget.full_name} ({enrollTarget.employee_id}) — Single face required
                </p>
              </div>
              <button onClick={() => { setEnrollTarget(null); setEnrollOverlay(null); setEnrollMsg(null); }}>
                <X className="w-4 h-4" />
              </button>
            </div>
            {enrollMsg && (
              <div className={`text-xs px-3 py-2 rounded-lg border ${
                enrollMsg.type === "success"
                  ? "bg-emerald-50 dark:bg-emerald-900/20 border-emerald-300 text-emerald-700 dark:text-emerald-300"
                  : "bg-red-50 dark:bg-red-900/20 border-red-300 text-red-700 dark:text-red-300"
              }`}>
                {enrollMsg.text}
              </div>
            )}
            <WebcamCapture onCapture={handleFaceEnroll} buttonLabel={busy ? "Enrolling..." : "Capture & Encrypt Template"} compact overlay={enrollOverlay} />
          </div>
        </div>
      )}
    </div>
  );
};
