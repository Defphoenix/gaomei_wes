import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import api from "../api/client";
import { useAuth } from "../context/AuthContext";
import type { Artifact, Job, Project, Variant } from "../types";

interface Detail extends Project {
  samples: { sample_id: string; role: string; role_label: string; local_path: string; received_at: string | null }[];
  artifacts: Artifact[];
  jobs: Job[];
  previous_analyses: { project_id: string; code: string; name: string }[];
}

interface ComputeNode {
  id: string;
  name: string;
  online: boolean;
  status: { hostname?: string };
  capabilities?: { reference_profiles?: string[] };
}

const defaults = {
  reference_profile: "grch38_wes", threads: 8, memory_gb: 32,
  min_tumor_af: 0.02, min_tlod: 6.3,
  run_bqsr: true, run_hla_typing: true, run_hla_binding: true,
  run_neoantigen: true, run_cnv: true, run_msi: true, run_sv: false,
};

export default function ProjectDetail() {
  const { id = "" } = useParams();
  const navigate = useNavigate();
  const { user } = useAuth();
  const [project, setProject] = useState<Detail | null>(null);
  const [variants, setVariants] = useState<Variant[]>([]);
  const [tab, setTab] = useState("overview");
  const [params, setParams] = useState(defaults);
  const [config, setConfig] = useState("");
  const [showSubmit, setShowSubmit] = useState(false);
  const [nodes, setNodes] = useState<ComputeNode[]>([]);
  const [targetNode, setTargetNode] = useState("");
  const [message, setMessage] = useState("");
  const load = () => Promise.all([
    api.get(`/projects/${id}/`), api.get(`/projects/${id}/variants/`),
  ]).then(([p, v]) => { setProject(p.data); setVariants(v.data.items); });
  useEffect(() => { void load(); }, [id]);
  useEffect(() => {
    api.get("/nodes/").then((response) => {
      const available = response.data.items as ComputeNode[];
      setNodes(available);
      const preferred = available.find((node) => node.online && node.name === "node9-wes-agent")
        || available.find((node) => node.online);
      if (preferred) setTargetNode(preferred.name);
    });
  }, []);

  async function submitJob(event: React.FormEvent) {
    event.preventDefault();
    await api.post(`/projects/${id}/jobs/`, {
      parameters: params, config_snapshot: config || undefined,
      target_node: targetNode,
      pipeline_version: "server-baseline-2026-07-22",
    });
    setShowSubmit(false); setMessage("任务已提交，等待管理员批准。"); load();
  }
  async function reviewVariant(item: Variant, status: string) {
    const note = window.prompt("审核备注", item.review_note || "") ?? item.review_note;
    await api.post(`/variants/${item.id}/review/`, { review_status: status, review_note: note });
    load();
  }
  async function openArtifact(artifact: Artifact, download: boolean) {
    const response = await api.post(`/artifacts/${artifact.id}/access/`, { download });
    window.open(response.data.url, "_blank", "noopener,noreferrer");
  }
  async function deleteProject() {
    if (!project) return;
    const confirmation = window.prompt(
      `此操作会永久删除本项目全部运行目录、结果和日志，但不会删除原始FASTQ。\n请输入项目编号确认：${project.code}`,
    );
    if (confirmation !== project.code) return;
    await api.delete(`/projects/${id}/delete/`, { data: { confirmation } });
    navigate("/projects", { replace: true });
  }
  const selectedNode = nodes.find((node) => node.name === targetNode);
  const referenceProfiles = selectedNode?.capabilities?.reference_profiles || ["grch38_wes"];
  if (!project) return <div className="portal-loading">正在加载项目...</div>;
  return <>
    <div className="page-heading">
      <div><Link className="back-link" to="/projects"><i className="fas fa-arrow-left" /> 项目中心</Link>
        <h2>{project.name}</h2><p>{project.code} · {project.patient_name} · {project.patient_no}</p></div>
      <div className="heading-actions">
        <span className={`status-pill status-${project.status}`}>{project.status_label}</span>
        {user?.role === "admin" && <button className="button button-danger" onClick={deleteProject}>
          <i className="fas fa-trash-alt" /> 删除项目
        </button>}
        <button className="button button-primary" onClick={() => setShowSubmit(true)}><i className="fas fa-play" /> 新建分析</button>
      </div>
    </div>
    {message && <div className="portal-notice">{message}</div>}
    <div className="portal-tabs">
      {["overview", "variants", "artifacts", "history"].map((value) =>
        <button className={tab === value ? "active" : ""} onClick={() => setTab(value)} key={value}>
          {{ overview: "项目概览", variants: "最终突变", artifacts: "报告与文件", history: "历史 Revision" }[value]}
        </button>)}
    </div>
    {tab === "overview" && <div className="detail-grid">
      <section className="portal-panel"><div className="panel-head"><div><h2>样本信息</h2><p>FASTQ路径仅在本地显示</p></div></div>
        <div className="sample-list">{project.samples.map((s) => <article key={s.sample_id}>
          <span className={`sample-role ${s.role}`}>{s.role_label}</span><div><b>{s.sample_id}</b><small>{s.local_path}</small></div>
        </article>)}</div></section>
      <section className="portal-panel"><div className="panel-head"><div><h2>当前任务</h2><p>R{project.job?.revision || 0}</p></div></div>
        {project.job ? <div className="job-summary"><div className="progress-large"><i style={{ width: `${project.job.progress_percent}%` }} /></div>
          <strong>{project.job.status_label} · {project.job.progress_percent}%</strong>
          <p>{project.job.message || "等待任务状态"}</p>
          <div className="inline-actions"><Link className="button button-small button-outline" to={`/jobs/${project.job.id}/logs`}>查看完整日志</Link>
            <Link className="button button-small button-outline" to={`/reports/${project.id}`}>查看患者报告</Link></div></div> :
          <div className="empty-state">尚未创建分析任务</div>}
      </section>
      <section className="portal-panel form-span"><div className="panel-head"><div><h2>既往分析关联</h2><p>同一患者的历史项目和结果</p></div></div>
        {project.previous_analyses.length ? project.previous_analyses.map((p) =>
          <Link className="history-link" to={`/projects/${p.project_id}`} key={p.project_id}><b>{p.code}</b><span>{p.name}</span><i className="fas fa-arrow-right" /></Link>)
          : <div className="empty-state">未关联既往分析</div>}</section>
    </div>}
    {tab === "variants" && <section className="portal-panel">
      <div className="panel-head"><div><h2>最终报告突变</h2><p>仅展示当前 revision 的 reportable 结果，共 {variants.length} 条</p></div>
        <Link to={`/evidence/${project.id}`} className="button button-small button-outline">双 IGV 证据</Link></div>
      <div className="table-wrap"><table className="project-table dense-table"><thead><tr>
        <th>基因/类型</th><th>位置</th><th>HGVS</th><th>TLOD</th><th>Tumor</th><th>Normal</th><th>审核</th><th></th>
      </tr></thead><tbody>{variants.map((v) => <tr key={v.id}>
        <td><b>{v.gene || "-"}</b><small>{v.variant_type || v.consequence}</small></td>
        <td>{v.chrom}:{v.pos}<br /><small>{v.ref}→{v.alt}</small></td>
        <td>{v.hgvsp || v.hgvsc || "-"}</td><td>{v.tlod ?? "-"}</td>
        <td>{v.tumor_dp ?? "-"}× / {v.tumor_af == null ? "-" : `${(v.tumor_af * 100).toFixed(2)}%`}</td>
        <td>{v.normal_dp ?? "-"}× / {v.normal_af == null ? "-" : `${(v.normal_af * 100).toFixed(2)}%`}</td>
        <td><span className={`status-pill review-${v.review_status}`}>{v.review_status}</span></td>
        <td><div className="row-actions"><button title="接受" onClick={() => reviewVariant(v, "accepted")}><i className="fas fa-check" /></button>
          <button title="拒绝" onClick={() => reviewVariant(v, "rejected")}><i className="fas fa-times" /></button></div></td>
      </tr>)}</tbody></table></div></section>}
    {tab === "artifacts" && <section className="portal-panel"><div className="panel-head"><div><h2>交付文件</h2><p>JSON、TSV、PDF、小BAM、配置和日志</p></div></div>
      <div className="artifact-grid">{project.artifacts.map((a) => <article key={a.id}><i className={`fas ${a.kind.includes("bam") ? "fa-dna" : a.kind.includes("pdf") ? "fa-file-pdf" : "fa-file-code"}`} />
        <div><b>{a.label}</b><small>{a.pair_id || a.sample_id || `R${a.revision}`}</small></div>
        <span className="artifact-actions">{a.can_view && <button title="查看" onClick={() => openArtifact(a, false)}><i className="fas fa-eye" /></button>}
          {a.can_download && <button title="下载" onClick={() => openArtifact(a, true)}><i className="fas fa-download" /></button>}
          {a.metadata_only && <i className="fas fa-shield-alt metadata-only-icon" title="大文件仅登记元数据" />}</span></article>)}</div></section>}
    {tab === "history" && <section className="portal-panel"><div className="panel-head"><div><h2>任务历史</h2><p>重跑不会覆盖旧日志和旧结果</p></div></div>
      <div className="timeline-list">{project.jobs.map((job) => <article key={job.id}><span>R{job.revision}</span><div><b>{job.status_label}</b><small>{new Date(job.updated_at).toLocaleString()} · {job.config_sha256?.slice(0, 12) || "无配置校验值"}</small></div>
        <Link to={`/jobs/${job.id}/logs`}>日志</Link></article>)}</div></section>}
    {showSubmit && <div className="portal-modal-backdrop"><div className="portal-modal">
      <div className="panel-head"><div><h2>创建分析 Revision</h2><p>开始运行后配置将被冻结</p></div><button className="icon-action" onClick={() => setShowSubmit(false)}><i className="fas fa-times" /></button></div>
      <form className="portal-form" onSubmit={submitJob}><div className="form-grid">
        <label className="form-span">执行节点<select value={targetNode} onChange={(e) => setTargetNode(e.target.value)} required>
          <option value="">请选择在线节点</option>
          {nodes.map((node) => <option key={node.id} value={node.name} disabled={!node.online}>
            {node.name} · {node.online ? "在线" : "离线"}{node.status?.hostname ? ` · ${node.status.hostname}` : ""}
          </option>)}
        </select></label>
        <label>参考 Profile<select value={params.reference_profile} onChange={(e) => setParams({ ...params, reference_profile: e.target.value })}>
          {referenceProfiles.map((profile) => <option value={profile} key={profile}>{profile}</option>)}
        </select></label>
        <label>线程<input type="number" value={params.threads} onChange={(e) => setParams({ ...params, threads: Number(e.target.value) })} /></label>
        <label>内存 GB<input type="number" value={params.memory_gb} onChange={(e) => setParams({ ...params, memory_gb: Number(e.target.value) })} /></label>
        <label>最低 Tumor AF<input type="number" step="0.001" value={params.min_tumor_af} onChange={(e) => setParams({ ...params, min_tumor_af: Number(e.target.value) })} /></label>
        <label>最低 TLOD<input type="number" step="0.1" value={params.min_tlod} onChange={(e) => setParams({ ...params, min_tlod: Number(e.target.value) })} /></label>
        <fieldset className="form-span module-options"><legend>分析模块</legend>
          {[
            ["run_bqsr", "BQSR"],
            ["run_hla_typing", "HLA分型"],
            ["run_hla_binding", "HLA结合预测"],
            ["run_neoantigen", "新抗原"],
            ["run_cnv", "CNV"],
            ["run_msi", "MSI"],
            ["run_sv", "SV"],
          ].map(([key, label]) => <label className="check-option" key={key}>
            <input type="checkbox" checked={Boolean(params[key as keyof typeof params])}
              onChange={(e) => setParams({ ...params, [key]: e.target.checked })} />
            <span>{label}</span>
          </label>)}
        </fieldset>
        <label className="form-span">高级 Config（可选）<textarea rows={9} value={config} onChange={(e) => setConfig(e.target.value)} placeholder="留空时根据参数表自动生成；也可以粘贴完整 config 快照" /></label>
      </div><div className="modal-actions"><button type="button" className="button button-outline" onClick={() => setShowSubmit(false)}>取消</button><button className="button button-primary">提交审核</button></div></form>
    </div></div>}
  </>;
}
