import { Navigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";

export default function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const { isAuthenticated, isLoading, user } = useAuth();
  if (isLoading) return <div className="portal-loading">正在加载工作台...</div>;
  if (!isAuthenticated) return <Navigate to="/login" replace />;
  if (!user?.is_staff) return <div className="portal-loading">本地工作台仅限分析团队使用。</div>;
  return <>{children}</>;
}
