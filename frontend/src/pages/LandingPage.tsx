import React from "react";
import { Link } from "react-router-dom";
import { ArrowRight, Lock, Shield, ShieldCheck, UserCheck, Users } from "lucide-react";

export const LandingPage: React.FC = () => {
  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-950 via-navy-800 to-slate-900 text-white flex flex-col">
      <header className="max-w-6xl w-full mx-auto px-6 py-6 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-blue-600 flex items-center justify-center shadow-lg shadow-blue-600/30">
            <Shield className="w-6 h-6 text-white" />
          </div>
          <div>
            <div className="font-bold text-lg leading-tight">IndusShield AI</div>
            <div className="text-xs text-teal-400">Industrial Manufacturing Solutions Pvt. Ltd.</div>
          </div>
        </div>
        <span className="text-xs px-3 py-1 rounded-full bg-white/10 border border-white/15 text-slate-200">
          Zero-Trust Adaptive Auth Platform
        </span>
      </header>

      <main className="flex-1 max-w-6xl w-full mx-auto px-6 py-10 flex flex-col justify-center">
        <div className="max-w-2xl mb-12">
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-teal-500/15 border border-teal-400/30 text-teal-300 text-xs font-medium mb-4">
            <ShieldCheck className="w-3.5 h-3.5" /> Enterprise AI Security Intelligence
          </div>
          <h1 className="text-4xl md:text-5xl font-bold tracking-tight leading-tight">
            Industrial Adaptive Authentication & AI Security Platform
          </h1>
          <p className="mt-4 text-slate-300 text-base leading-relaxed">
            Protect industrial employee accounts with computer vision identity verification, typing behavioural biometrics, adaptive risk scoring, Hyderabad location intelligence, and real-time Security Operations Centre analytics.
          </p>
        </div>

        <div className="grid md:grid-cols-2 gap-6">
          <Link
            to="/employee/login"
            className="group rounded-2xl bg-white/5 hover:bg-white/10 border border-white/15 hover:border-blue-400/60 p-7 transition backdrop-blur-sm"
          >
            <div className="w-12 h-12 rounded-xl bg-blue-600/20 text-blue-400 flex items-center justify-center mb-5">
              <UserCheck className="w-6 h-6" />
            </div>
            <h2 className="text-xl font-semibold text-white">Employee Portal Login</h2>
            <p className="mt-2 text-sm text-slate-300 leading-relaxed">
              Multi-stage adaptive authentication with email/password, webcam face verification, typing cadence check, and risk-based Email OTP.
            </p>
            <div className="mt-5 inline-flex items-center gap-2 text-sm font-medium text-blue-400 group-hover:translate-x-1 transition">
              Continue as Employee <ArrowRight className="w-4 h-4" />
            </div>
          </Link>

          <Link
            to="/admin/login"
            className="group rounded-2xl bg-white/5 hover:bg-white/10 border border-white/15 hover:border-teal-400/60 p-7 transition backdrop-blur-sm"
          >
            <div className="w-12 h-12 rounded-xl bg-teal-600/20 text-teal-400 flex items-center justify-center mb-5">
              <Lock className="w-6 h-6" />
            </div>
            <h2 className="text-xl font-semibold text-white">Administrator SOC Login</h2>
            <p className="mt-2 text-sm text-slate-300 leading-relaxed">
              Standard email and password access with no biometric monitoring. Manage employees, inspect alerts, view 3D analytics, and export incident reports.
            </p>
            <div className="mt-5 inline-flex items-center gap-2 text-sm font-medium text-teal-400 group-hover:translate-x-1 transition">
              Continue as Administrator <ArrowRight className="w-4 h-4" />
            </div>
          </Link>
        </div>

        <div className="mt-10 grid sm:grid-cols-2 gap-4 text-xs text-slate-300">
          <div className="rounded-xl bg-black/25 border border-white/10 p-4 flex items-start gap-3">
            <Users className="w-4 h-4 text-blue-400 shrink-0 mt-0.5" />
            <div>
              <div className="font-semibold text-white">Employee Access</div>
              <div className="mt-1 text-slate-300">No demo employees seeded.</div>
              <div className="text-slate-400">Register employees in Admin → Employees & Enrollment.</div>
            </div>
          </div>
          <div className="rounded-xl bg-black/25 border border-white/10 p-4 flex items-start gap-3">
            <Shield className="w-4 h-4 text-teal-400 shrink-0 mt-0.5" />
            <div>
              <div className="font-semibold text-white">Demo Administrator Credentials</div>
              <div className="font-mono mt-1 text-slate-300">admin@industrial-mfg.local</div>
              <div className="font-mono text-slate-400">Admin@12345</div>
            </div>
          </div>
        </div>
      </main>
    </div>
  );
};
