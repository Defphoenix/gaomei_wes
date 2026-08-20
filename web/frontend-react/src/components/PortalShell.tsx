import { NavLink, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";

const nav = [
  ["/dashboard", "fa-th-large", "工作台"],
  ["/projects", "fa-vials", "项目中心"],
  ["/jobs", "fa-code-branch", "分析任务"],
  ["/system/nodes", "fa-server", "计算节点"],
  ["/system/audit", "fa-shield-alt", "操作审计"],
];

export default function PortalShell({ children }: { children: React.ReactNode }) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  return <div className="portal-page">
    <aside className="portal-sidebar">
      <NavLink to="/dashboard" className="portal-logo">
        <span className="brand-mark"><i className="fas fa-dna" /></span>
        <span><b>Gomics</b><small>WES 本地工作台</small></span>
      </NavLink>
      <nav>{nav.map(([to, icon, label]) =>
        <NavLink key={to} to={to} className={({ isActive }) => isActive ? "active" : ""}>
          <i className={`fas ${icon}`} />{label}
        </NavLink>)}
      </nav>
      <div className="node-card">
        <span><i className="fas fa-circle" /> 本地分析系统</span>
        <b>数据保留在内网</b>
        <small>云端同步接口当前未启用</small>
      </div>
    </aside>
    <main className="portal-main">
      <header className="portal-topbar">
        <div><h1>高美 WES 分析工作台</h1><p>服务器流水线基线 · GRCh38 · 配对分析</p></div>
        <div className="portal-top-actions">
          <span className="portal-user-copy"><b>{user?.display_name}</b><small>{user?.role}</small></span>
          <div className="portal-avatar">{user?.display_name?.slice(0, 1).toUpperCase()}</div>
          <button title="退出" onClick={async () => { await logout(); navigate("/login"); }}>
            <i className="fas fa-sign-out-alt" />
          </button>
        </div>
      </header>
      <section className="portal-content">{children}</section>
    </main>
  </div>;
}
