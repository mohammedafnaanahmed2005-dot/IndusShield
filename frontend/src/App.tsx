import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AlertProvider } from "./context/AlertContext";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { ThemeProvider } from "./context/ThemeContext";
import { AppLayout } from "./layouts/AppLayout";
import { ActiveSessions } from "./pages/ActiveSessions";
import { AdminDashboard } from "./pages/AdminDashboard";
import { AdminLogin } from "./pages/AdminLogin";
import { EmployeeLogin } from "./pages/EmployeeLogin";
import { EmployeeManagement } from "./pages/EmployeeManagement";
import { EmployeePortal } from "./pages/EmployeePortal";
import { EmployeeVerify } from "./pages/EmployeeVerify";
import { IncidentReports } from "./pages/IncidentReports";
import { LandingPage } from "./pages/LandingPage";
import { LocationIntelligence } from "./pages/LocationIntelligence";
import { SecurityAlgorithms } from "./pages/SecurityAlgorithms";

const Protected: React.FC<{ role?: "admin" | "employee"; children: React.ReactNode }> = ({ role, children }) => {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50 dark:bg-slate-950 text-sm text-slate-500">
        Loading security session...
      </div>
    );
  }
  if (!user) return <Navigate to="/" replace />;
  if (role === "admin" && user.role !== "admin") return <Navigate to="/employee" replace />;
  return <AppLayout>{children}</AppLayout>;
};

export const App: React.FC = () => {
  return (
    <ThemeProvider>
      <AuthProvider>
        <AlertProvider>
          <BrowserRouter>
            <Routes>
              <Route path="/" element={<LandingPage />} />
              <Route path="/admin/login" element={<AdminLogin />} />
              <Route path="/employee/login" element={<EmployeeLogin />} />

              <Route path="/admin" element={<Protected role="admin"><AdminDashboard /></Protected>} />
              <Route path="/admin/employees" element={<Protected role="admin"><EmployeeManagement /></Protected>} />
              <Route path="/admin/locations" element={<Protected role="admin"><LocationIntelligence /></Protected>} />
              <Route path="/admin/incidents" element={<Protected role="admin"><IncidentReports /></Protected>} />
              <Route path="/admin/sessions" element={<Protected role="admin"><ActiveSessions /></Protected>} />
              <Route path="/admin/algorithms" element={<Protected role="admin"><SecurityAlgorithms /></Protected>} />

              <Route path="/employee" element={<Protected role="employee"><EmployeePortal /></Protected>} />
              <Route path="/employee/verify" element={<Protected role="employee"><EmployeeVerify /></Protected>} />

              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </BrowserRouter>
        </AlertProvider>
      </AuthProvider>
    </ThemeProvider>
  );
};

export default App;
