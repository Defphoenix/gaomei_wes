import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import api from "../api/client";
import type { Job } from "../types";

interface ComputeNode {
  id: string;
  name: string;
  platform: string;
  online: boolean;
  status: { hostname?: string; output_root?: string; execution_scope?: string };
}

export default function Jobs() {
  const navigate = useNavigate();
  const [items, setItems] = useState<Job[]>([]);
  const [query, setQuery] = useState("");
  const [showSmoke, setShowSmoke] = useState(false);
  const [creating, setCreating] = useState(false);
  const [smokeError, setSmokeError] = useState("");
  const [nodes, setNodes] = useState<ComputeNode[]>([]);
  const [smoke, setSmoke] = useState({ read_pairs: 100, read_length: 100, seed: 42, target_node: "" });
  const load = () => api.get("/jobs/", { params: { q: query } }).then((r) => setItems(r.data.items));
  useEffect(() => {
    void load();
    api.get("/nodes/").then((response) => {
      const available = response.data.items as ComputeNode[];
      setNodes(available);
      const preferred = available.find((node) => node.online && node.name === "local-fastq-smoke-agent")
        || available.find((node) => node.online);
      if (preferred) setSmoke((current) => ({ ...current, target_node: current.target_node || preferred.name }));
    });
  }, []);
  async function action(job: Job, name: string) {
    const labels: Record<string, string> = { pause: "请求暂停", resume: "继续", cancel: "取消", rerun: "创建新revision重跑", archive: "归档" };
    if (!window.confirm(`确认${labels[name]}任务 R${job.revision}？`)) return;
    await api.post(`/jobs/${job.id}/${name}/`, {});
    load();
  }
  async function createSmoke(event: React.FormEvent) {
    event.preventDefault();
    setCreating(true);
    setSmokeError("");
    try {
      const response = await api.post("/jobs/fastq-smoke/", smoke);
      setShowSmoke(false);
      navigate(`/jobs/${response.data.id}/logs`);
    } catch (error: any) {
      setSmokeError(error.response?.data?.error || "创建测试任务失败");
    } finally {
      setCreating(false);
    }
  }
  return <>
    <div className="page-heading"><div><span className="eyebrow">ANALYSIS QUEUE</span><h2>分析任务</h2>
      <p>每个项目一行查看状态；历史 revision 和日志永久保留。</p></div>
      <div className="heading-actions"><button className="button button-primary" onClick={() => setShowSmoke(true)}>
        <i className="fas fa-vial" /> FASTQ连通测试
      </button></div></div>
    <section className="portal-panel"><div className="panel-head"><div><h2>任务列表</h2><p>{items.length} 个任务</p></div>
      <form className="project-search" onSubmit={(e) => { e.preventDefault(); load(); }}><i className="fas fa-search" /><input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="项目或患者" /></form></div>
      <div className="table-wrap"><table className="project-table"><thead><tr>
        <th>项目</th><th>Revision</th><th>状态/步骤</th><th>进度</th><th>节点</th><th>更新时间</th><th>操作</th>
      </tr></thead><tbody>{items.map((job) => <tr key={job.id}>
        <td><b>{job.project_code}</b><small>{job.patient_name} · {job.project_name}</small></td><td>R{job.revision}</td>
        <td><span className={`status-pill status-${job.status}`}>{job.status_label}</span><br /><small>{job.progress_step || "-"}</small></td>
        <td><div className="progress-cell"><span><i style={{ width: `${job.progress_percent}%` }} /></span><b>{job.progress_percent}%</b></div></td>
        <td>{job.node || job.target_node || "待指定"}</td><td>{new Date(job.updated_at).toLocaleString()}</td>
        <td><div className="row-actions">
          <Link title="查看日志" to={`/jobs/${job.id}/logs`}><i className="fas fa-terminal" /></Link>
          {job.status === "submitted" && <button title="批准" onClick={async () => { await api.post(`/jobs/${job.id}/approve/`); load(); }}><i className="fas fa-check" /></button>}
          {["queued", "claimed", "running"].includes(job.status) && <button title="暂停" onClick={() => action(job, "pause")}><i className="fas fa-pause" /></button>}
          {job.status === "paused" && <button title="从安全步骤继续" onClick={() => action(job, "resume")}><i className="fas fa-play" /></button>}
          {!["succeeded", "failed", "canceled", "archived"].includes(job.status) && <button title="取消" onClick={() => action(job, "cancel")}><i className="fas fa-stop" /></button>}
          {["succeeded", "failed", "canceled", "paused"].includes(job.status) && <button title="重跑" onClick={() => action(job, "rerun")}><i className="fas fa-redo" /></button>}
          {["succeeded", "failed", "canceled"].includes(job.status) && <button title="归档任务" onClick={() => action(job, "archive")}><i className="fas fa-archive" /></button>}
        </div></td>
      </tr>)}</tbody></table></div>
    </section>
    {showSmoke && <div className="portal-modal-backdrop"><div className="portal-modal smoke-modal">
      <div className="panel-head"><div><h2>模拟 FASTQ 连通测试</h2><p>仅测试网页调度、实时日志和文件交付</p></div>
        <button className="icon-action" onClick={() => setShowSmoke(false)}><i className="fas fa-times" /></button></div>
      <form className="portal-form" onSubmit={createSmoke}>
        {smokeError && <div className="portal-notice error">{smokeError}</div>}
        <div className="form-grid">
          <label className="form-span">执行节点<select value={smoke.target_node}
            onChange={(e) => setSmoke({ ...smoke, target_node: e.target.value })} required>
            <option value="">请选择在线节点</option>
            {nodes.map((node) => <option key={node.id} value={node.name} disabled={!node.online}>
              {node.name} · {node.online ? "在线" : "离线"}{node.status?.hostname ? ` · ${node.status.hostname}` : ""}
            </option>)}
          </select><small className="field-help">任务参数通过本地控制端发送；FASTQ在所选节点本地生成，不经过浏览器上传。</small></label>
          <label>Read pairs<input type="number" min="10" max="10000" value={smoke.read_pairs}
            onChange={(e) => setSmoke({ ...smoke, read_pairs: Number(e.target.value) })} /></label>
          <label>Read length (bp)<input type="number" min="30" max="300" value={smoke.read_length}
            onChange={(e) => setSmoke({ ...smoke, read_length: Number(e.target.value) })} /></label>
          <label>随机种子<input type="number" value={smoke.seed}
            onChange={(e) => setSmoke({ ...smoke, seed: Number(e.target.value) })} /></label>
        </div>
        <div className="modal-actions"><button type="button" className="button button-outline" onClick={() => setShowSmoke(false)}>取消</button>
          <button className="button button-primary" disabled={creating}><i className="fas fa-play" /> {creating ? "正在创建..." : "创建并运行"}</button></div>
      </form>
    </div></div>}
  </>;
}
