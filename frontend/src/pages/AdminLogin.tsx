import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowLeft, Lock, Shield } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { api } from "../services/api";

export const AdminLogin: React.FC = () => {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const { setAuth } = useAuth();
  const navigate = useNavigate();

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const { data } = await api.post("/api/auth/admin/login", {
        email: email.trim(),
        password,
      });
      if (!data?.access_token || !data?.user) {
        setError("Backend API did not return a valid login response. Verify VITE_API_URL points to the FastAPI server.");
        return;
      }
      setAuth(data.access_token, data.refresh_token, data.session_id, data.user);
      navigate("/admin");
    } catch (err: unknown) {
      const axErr = err as { response?: { status?: number; data?: { detail?: string } }; message?: string };
      if (!axErr.response) {
        setError("Unable to reach authentication server. Verify VITE_API_URL and backend CORS settings.");
      } else if (axErr.response.status === 405) {
        setError(
          "HTTP 405 Method Not Allowed: Vercel routed this request to the frontend. Confirm this deployment uses the repository root with the frontend and backend services, and remove any incorrect VITE_API_URL override."
        );
      } else {
        setError(axErr.response?.data?.detail || `Administrator login failed (HTTP ${axErr.response.status}).`);
      }
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-100 dark:bg-slate-950 flex items-center justify-center p-6">
      <div className="w-full max-w-md enterprise-card p-8 shadow-lg">
        <Link to="/" className="inline-flex items-center gap-1.5 text-xs text-slate-500 hover:text-blue-600 mb-6">
          <ArrowLeft className="w-3.5 h-3.5" /> Back to portal selection
        </Link>

        <div className="flex items-center gap-3 mb-6">
          <div className="w-10 h-10 rounded-xl bg-navy-800 text-teal-400 flex items-center justify-center">
            <Shield className="w-5 h-5" />
          </div>
          <div>
            <h1 className="text-xl font-bold text-slate-900 dark:text-white">Administrator Sign In</h1>
            <p className="text-xs text-slate-500">Email & password only • No biometric monitoring</p>
          </div>
        </div>

        <form onSubmit={handleSubmit} autoComplete="off" className="space-y-4">
          <div>
            <label className="block text-xs font-medium text-slate-700 dark:text-slate-300 mb-1">Admin Email</label>
            <input type="email" name="admin_email_input" autoComplete="off" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="Enter admin email" className="input-field" />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700 dark:text-slate-300 mb-1">Password</label>
            <input type="password" name="admin_pass_input" autoComplete="new-password" required value={password} onChange={(e) => setPassword(e.target.value)} placeholder="Enter password" className="input-field" />
          </div>

          {error && <div className="text-xs text-red-600 bg-red-50 dark:bg-red-900/20 px-3 py-2 rounded-lg">{error}</div>}

          <button type="submit" disabled={busy} className="btn-primary w-full py-2.5">
            <Lock className="w-4 h-4" /> {busy ? "Signing in..." : "Sign In to SOC Dashboard"}
          </button>
        </form>
      </div>
    </div>
  );
};
