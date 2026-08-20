import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import api from "../api/client";

export default function SystemPage() {
  const { view = "nodes" } = useParams();
  const [items, setItems] = useState<any[]>([]);
  useEffect(() => {
    api.get(view === "audit" ? "/audit-logs/" : "/nodes/").then((r) => setItems(r.data.items));
  }, [view]);
  return <>
    <div className="page-heading"><div><span className="eyebrow">{view === "audit" ? "AUDIT TRAIL" : "COMPUTE NODES"}</span>
      <h2>{view === "audit" ? "操作审计" : "计算节点"}</h2><p>{view === "audit" ? "登录、项目、任务、审核和文件访问均可追溯。" : "WES计算节点执行器、资源和在线状态。"}</p></div></div>
    <section className="portal-panel"><div className="table-wrap"><table className="project-table"><thead><tr>
      {view === "audit" ? <><th>时间</th><th>操作</th><th>用户</th><th>项目</th><th>IP</th></> :
        <><th>节点</th><th>平台</th><th>状态</th><th>磁盘</th><th>最后心跳</th></>}
    </tr></thead><tbody>{items.map((item, index) => view === "audit" ? <tr key={index}>
      <td>{new Date(item.created_at).toLocaleString()}</td><td>{item.action}</td><td>{item.actor}</td><td>{item.project || "-"}</td><td>{item.ip_address || "-"}</td>
    </tr> : <tr key={item.id}><td><b>{item.name}</b></td><td>{item.platform}</td><td><span className={`status-pill ${item.online ? "status-succeeded" : "status-failed"}`}>{item.online ? "在线" : "离线"}</span></td>
      <td>{item.status?.disk_free_gb ?? "-"} GB</td><td>{item.last_seen_at ? new Date(item.last_seen_at).toLocaleString() : "-"}</td></tr>)}</tbody></table></div></section>
  </>;
}
