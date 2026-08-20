import { lazy, Suspense } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider } from "./context/AuthContext";
import ProtectedRoute from "./components/ProtectedRoute";
import PortalShell from "./components/PortalShell";
import Login from "./pages/Login";

const Dashboard = lazy(() => import("./pages/Dashboard"));
const Projects = lazy(() => import("./pages/Projects"));
const ProjectDetail = lazy(() => import("./pages/ProjectDetail"));
const Jobs = lazy(() => import("./pages/Jobs"));
const JobLogs = lazy(() => import("./pages/JobLogs"));
const ReportPage = lazy(() => import("./pages/ReportPage"));
const EvidencePage = lazy(() => import("./pages/EvidencePage"));
const SystemPage = lazy(() => import("./pages/SystemPage"));

function Internal({ children }: { children: React.ReactNode }) {
  return <ProtectedRoute><PortalShell><Suspense fallback={<div className="portal-loading">正在加载页面...</div>}>{children}</Suspense></PortalShell></ProtectedRoute>;
}

export default function App() {
  return <AuthProvider><BrowserRouter><Routes>
    <Route path="/login" element={<Login />} />
    <Route path="/dashboard" element={<Internal><Dashboard /></Internal>} />
    <Route path="/projects" element={<Internal><Projects /></Internal>} />
    <Route path="/projects/:id" element={<Internal><ProjectDetail /></Internal>} />
    <Route path="/jobs" element={<Internal><Jobs /></Internal>} />
    <Route path="/jobs/:id/logs" element={<Internal><JobLogs /></Internal>} />
    <Route path="/reports/:id" element={<Internal><ReportPage /></Internal>} />
    <Route path="/evidence/:id" element={<Internal><EvidencePage /></Internal>} />
    <Route path="/system/:view" element={<Internal><SystemPage /></Internal>} />
    <Route path="*" element={<Navigate to="/dashboard" replace />} />
  </Routes></BrowserRouter></AuthProvider>;
}
