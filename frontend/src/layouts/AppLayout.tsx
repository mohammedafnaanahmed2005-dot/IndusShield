import React, { useState } from "react";
import { NavLink, useLocation, useNavigate } from "react-router-dom";
import {
  Activity,
  AlertTriangle,
  Bell,
  ChevronLeft,
  ChevronRight,
  Cpu,
  FileWarning,
  LayoutDashboard,
  LogOut,
  MapPin,
  Moon,
  Search,
  Shield,
  Sun,
  Users,
  Volume2,
  VolumeX,
  Wrench,
  X,
} from "lucide-react";
import { useAlerts } from "../context/AlertContext";
import { useAuth } from "../context/AuthContext";
import { useTheme } from "../context/ThemeContext";

const ADMIN_NAV = [
  { to: "/admin", label: "SOC Dashboard", icon: LayoutDashboard, end: true },
  { to: "/admin/employees", label: "Employees & Enrollment", icon: Users },
  { to: "/admin/locations", label: "Location Intelligence", icon: MapPin },
  { to: "/admin/incidents", label: "Incident Reports", icon: FileWarning },
  { to: "/admin/sessions", label: "Active Sessions", icon: Activity },
  { to: "/admin/algorithms", label: "AI & Security Engine", icon: Cpu },
];

const EMPLOYEE_NAV = [
  { to: "/employee", label: "Industrial Portal", icon: Wrench, end: true },
  { to: "/employee/verify", label: "Security Check", icon: Shield },
];

export const AppLayout: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { user, logout } = useAuth();
  const { dark, toggle } = useTheme();
  const { alerts, activeBanner, soundEnabled, toggleSound, dismissBanner } = useAlerts();
  const [collapsed, setCollapsed] = useState(false);
  const [showNotifs, setShowNotifs] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const location = useLocation();
  const navigate = useNavigate();

  const navItems = user?.role === "admin" ? ADMIN_NAV : EMPLOYEE_NAV;
  const currentTitle = navItems.find((n) => (n.end ? location.pathname === n.to : location.pathname.startsWith(n.to)))?.label || "Overview";

  const handleLogout = async () => {
    await logout();
    navigate("/");
  };

  return (
    <div className="flex min-h-screen bg-slate-50 dark:bg-slate-950">
      {/* Dark Navy Sidebar */}
      <aside
        className={`${collapsed ? "w-20" : "w-64"} hidden md:flex flex-col bg-navy-800 text-slate-200 border-r border-slate-800 transition-all duration-200 shrink-0`}
      >
        <div className="flex items-center justify-between px-4 h-16 border-b border-slate-800">
          <div className="flex items-center gap-2.5 overflow-hidden">
            <div className="w-9 h-9 rounded-lg bg-blue-600 flex items-center justify-center shrink-0">
              <Shield className="w-5 h-5 text-white" />
            </div>
            {!collapsed && (
              <div className="truncate">
                <div className="text-sm font-bold text-white leading-tight">IndusShield AI</div>
                <div className="text-[11px] text-teal-400 font-medium">Adaptive Auth SOC</div>
              </div>
            )}
          </div>
          <button
            onClick={() => setCollapsed((c) => !c)}
            className="p-1.5 rounded-md text-slate-400 hover:text-white hover:bg-slate-700/60"
            title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {collapsed ? <ChevronRight className="w-4 h-4" /> : <ChevronLeft className="w-4 h-4" />}
          </button>
        </div>

        <nav className="flex-1 p-3 space-y-1">
          {navItems.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                className={({ isActive }) =>
                  `flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition ${
                    isActive
                      ? "bg-blue-600 text-white shadow-sm"
                      : "text-slate-300 hover:bg-slate-800 hover:text-white"
                  }`
                }
              >
                <Icon className="w-4 h-4 shrink-0" />
                {!collapsed && <span className="truncate">{item.label}</span>}
              </NavLink>
            );
          })}
        </nav>

        <div className="p-3 border-t border-slate-800">
          {!collapsed && (
            <div className="mb-3 px-3 py-2 rounded-lg bg-slate-800/70 text-xs">
              <div className="text-slate-400">Signed in as</div>
              <div className="font-semibold text-white truncate">{user?.full_name}</div>
              <div className="text-teal-400 uppercase text-[10px] tracking-wider mt-0.5">{user?.role}</div>
            </div>
          )}
          <button
            onClick={handleLogout}
            className="w-full flex items-center justify-center gap-2 px-3 py-2 rounded-lg text-sm text-slate-300 hover:bg-red-600/20 hover:text-red-300 transition"
          >
            <LogOut className="w-4 h-4" />
            {!collapsed && <span>Sign Out</span>}
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Topbar */}
        <header className="h-16 bg-white dark:bg-slate-900 border-b border-slate-200 dark:border-slate-800 px-6 flex items-center justify-between gap-4 sticky top-0 z-20">
          <div>
            <div className="text-xs text-slate-500 dark:text-slate-400">
              Industrial Manufacturing Solutions Pvt. Ltd. / <span className="text-blue-600 dark:text-blue-400 font-medium">{currentTitle}</span>
            </div>
            <h1 className="text-base font-semibold text-slate-900 dark:text-white leading-tight">{currentTitle}</h1>
          </div>

          <div className="flex items-center gap-2">
            {user?.role === "admin" && (
              <div className="hidden lg:flex items-center relative mr-2">
                <Search className="w-4 h-4 text-slate-400 absolute left-3" />
                <input
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && searchQuery.trim()) {
                      navigate(`/admin/employees?q=${encodeURIComponent(searchQuery.trim())}`);
                    }
                  }}
                  placeholder="Search employees..."
                  className="pl-9 pr-3 py-1.5 w-52 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-500/30"
                />
              </div>
            )}

            <button
              onClick={toggleSound}
              className={`p-2 rounded-lg border transition ${
                soundEnabled
                  ? "border-teal-500 text-teal-600 bg-teal-50 dark:bg-teal-900/20"
                  : "border-slate-200 dark:border-slate-700 text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800"
              }`}
              title={soundEnabled ? "Audible security alerts enabled" : "Enable audible security alerts"}
            >
              {soundEnabled ? <Volume2 className="w-4 h-4" /> : <VolumeX className="w-4 h-4" />}
            </button>

            <button
              onClick={toggle}
              className="p-2 rounded-lg border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
              title="Toggle light/dark theme"
            >
              {dark ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
            </button>

            <div className="relative">
              <button
                onClick={() => setShowNotifs((s) => !s)}
                className="p-2 rounded-lg border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 relative"
              >
                <Bell className="w-4 h-4" />
                {alerts.length > 0 && (
                  <span className="absolute -top-1 -right-1 w-4 h-4 rounded-full bg-red-600 text-[10px] text-white flex items-center justify-center font-bold">
                    {Math.min(alerts.length, 9)}
                  </span>
                )}
              </button>
              {showNotifs && (
                <div className="absolute right-0 mt-2 w-80 enterprise-card p-3 shadow-xl z-40">
                  <div className="flex items-center justify-between mb-2">
                    <span className="text-xs font-semibold uppercase tracking-wide text-slate-500">Live Alerts</span>
                    <button onClick={() => setShowNotifs(false)} className="text-slate-400 hover:text-slate-600">
                      <X className="w-3.5 h-3.5" />
                    </button>
                  </div>
                  {alerts.length === 0 ? (
                    <div className="text-xs text-slate-500 py-4 text-center">No live alerts this session.</div>
                  ) : (
                    <div className="space-y-2 max-h-64 overflow-y-auto">
                      {alerts.map((a) => (
                        <div key={a.id} className="p-2 rounded-lg bg-slate-50 dark:bg-slate-800 text-xs">
                          <div className="font-semibold text-red-600 dark:text-red-400">{a.severity}: {a.event_type}</div>
                          <div className="text-slate-600 dark:text-slate-300 mt-0.5">{a.message}</div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>
          </div>
        </header>

        {/* Real-time Red Security Banner */}
        {activeBanner && (
          <div
            className={`px-6 py-3 flex items-center justify-between gap-4 text-sm font-medium ${
              activeBanner.severity === "CRITICAL"
                ? "bg-red-600 text-white"
                : "bg-amber-500 text-slate-950"
            }`}
          >
            <div className="flex items-center gap-2.5">
              <AlertTriangle className="w-4 h-4 shrink-0" />
              <span>
                <strong>{activeBanner.severity} — {activeBanner.event_type.replace(/_/g, " ")}</strong>
                {activeBanner.employee ? ` (${activeBanner.employee})` : ""}: {activeBanner.message}
              </span>
            </div>
            <button onClick={dismissBanner} className="p-1 rounded hover:bg-black/15">
              <X className="w-4 h-4" />
            </button>
          </div>
        )}

        <main className="flex-1 p-6 max-w-[1600px] w-full mx-auto">{children}</main>
      </div>
    </div>
  );
};
