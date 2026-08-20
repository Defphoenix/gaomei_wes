import { useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import api from "../api/client";
import type { Artifact, Job } from "../types";

interface LogItem { sequence: number; step_code: string; stream: string; text: string; created_at: string }
interface Detail extends Job {
  project_id: string;
  artifacts: Artifact[];
  execution: {
    target_node: string;
    claimed_node: string;
    platform: string;
    mode: string;
    cloud_sync: boolean;
    node_status: { hostname?: string; output_root?: string; control_server?: string; execution_scope?: string };
  };
  steps: { step_code: string; name: string; status: string; exit_code: number | null; error_summary: string }[];
}

export default function JobLogs() {
  const { id = "" } = useParams();
  const [job, setJob] = useState<Detail | null>(null);
  const [logs, setLogs] = useState<LogItem[]>([]);
  const [stream, setStream] = useState("");
  const [follow, setFollow] = useState(true);
  const [unseenLogs, setUnseenLogs] = useState(0);
  const terminal = useRef<HTMLDivElement>(null);
  useEffect(() => {
    let active = true; let after = 0;
    const poll = async () => {
      const [detail, result] = await Promise.all([
        api.get(`/jobs/${id}/`), api.get(`/jobs/${id}/logs/`, { params: { after, limit: 1000 } }),
      ]);
      if (!active) return;
      setJob(detail.data);
      if (result.data.items.length) {
        after = result.data.next_after;
        setLogs((old) => [...old, ...result.data.items]);
      }
    };
    poll(); const timer = window.setInterval(poll, 3000);
    return () => { active = false; window.clearInterval(timer); };
  }, [id]);
  useEffect(() => {
    if (!logs.length) return;
    if (follow) {
      const frame = window.requestAnimationFrame(() => {
        if (terminal.current) terminal.current.scrollTop = terminal.current.scrollHeight;
        setUnseenLogs(0);
      });
      return () => window.cancelAnimationFrame(frame);
    }
    setUnseenLogs((value) => value + 1);
  }, [logs, follow]);

  function handleTerminalScroll() {
    const element = terminal.current;
    if (!element || !follow) return;
    const distanceFromBottom = element.scrollHeight - element.scrollTop - element.clientHeight;
    if (distanceFromBottom > 80) setFollow(false);
  }

  function resumeFollowing() {
    setFollow(true);
    setUnseenLogs(0);
    window.requestAnimationFrame(() => {
      if (terminal.current) terminal.current.scrollTop = terminal.current.scrollHeight;
    });
  }
  const visible = stream ? logs.filter((row) => row.stream === stream) : logs;
  const summary = (job?.parameters?.result_summary || {}) as {
    data_source?: string; node_name?: string; hostname?: string;
    output_directory?: string; portal_destination?: string; cloud_sync?: boolean;
  };
  async function openArtifact(artifact: Artifact, download: boolean) {
    const response = await api.post(`/artifacts/${artifact.id}/access/`, { download });
    window.open(response.data.url, "_blank", "noopener,noreferrer");
  }
  if (!job) return <div className="portal-loading">正在读取任务日志...</div>;
  return <>
    <div className="page-heading"><div><Link className="back-link" to="/jobs"><i className="fas fa-arrow-left" /> 分析任务</Link>
      <h2>{job.project_code} · R{job.revision}</h2><p>{job.status_label} · 步骤 {job.progress_step || "-"}</p></div>
      <div className="heading-actions"><span className={`status-pill status-${job.status}`}>{job.progress_percent}%</span></div></div>
    <div className="log-layout">
      <aside className="portal-panel step-timeline"><div className="panel-head"><div><h2>步骤时间线</h2><p>{job.steps.length} 个已登记步骤</p></div></div>
        {job.steps.length ? job.steps.map((step) => <article key={step.step_code} className={step.status}><i className="fas fa-circle" /><div><b>{step.step_code} {step.name}</b><small>{step.status}{step.exit_code == null ? "" : ` · exit ${step.exit_code}`}</small></div></article>) :
          <div className="empty-state">等待 Agent 上报步骤</div>}
        <div className="execution-facts">
          <b>运行位置与数据边界</b>
          <dl>
            <dt>目标节点</dt><dd>{job.execution.target_node || "未指定"}</dd>
            <dt>实际节点</dt><dd>{summary.node_name || job.execution.claimed_node || "等待领取"}</dd>
            <dt>主机名称</dt><dd>{summary.hostname || job.execution.node_status?.hostname || "-"}</dd>
            <dt>数据来源</dt><dd>{summary.data_source || "由执行节点本地读取或生成"}</dd>
            <dt>工作目录</dt><dd title={summary.output_directory}>{summary.output_directory || job.execution.node_status?.output_root || "-"}</dd>
            <dt>云端同步</dt><dd><span className="local-only-badge">{summary.cloud_sync || job.execution.cloud_sync ? "已启用" : "未启用"}</span></dd>
          </dl>
        </div>
        <div className="job-artifacts">
          <b>输出文件</b>
          {job.artifacts.length ? job.artifacts.map((artifact) => <article key={artifact.id}>
            <i className="fas fa-file-alt" /><div><strong>{artifact.label}</strong>
              <small>{artifact.filename || artifact.sample_id} · {(artifact.size / 1024).toFixed(1)} KB
                {artifact.metadata_only ? " · 仅登记" : ""}</small></div>
            <span>{artifact.can_view && <button title="查看" onClick={() => openArtifact(artifact, false)}><i className="fas fa-eye" /></button>}
              {artifact.can_download && <button title="下载" onClick={() => openArtifact(artifact, true)}><i className="fas fa-download" /></button>}
              {artifact.metadata_only && <i className="fas fa-shield-alt metadata-only-icon" title="大文件仅登记元数据" />}</span>
          </article>) : <small className="artifact-waiting">任务完成后显示交付文件</small>}
        </div>
        <div className="config-block"><b>配置 SHA256</b><code>{job.config_sha256 || "-"}</code><details><summary>查看配置快照</summary><pre>{job.config_snapshot || "尚无快照"}</pre></details></div>
      </aside>
      <section className="portal-panel log-panel"><div className="panel-head"><div><h2>完整运行日志</h2><p>日志由执行节点实时回传；原始FASTQ不会经过浏览器上传</p></div>
        <div className="log-tools"><select value={stream} onChange={(e) => setStream(e.target.value)}><option value="">全部流</option><option value="stdout">stdout</option><option value="stderr">stderr</option><option value="system">system</option></select>
          <label><input type="checkbox" checked={follow} onChange={(e) => e.target.checked ? resumeFollowing() : setFollow(false)} /> 跟随最新日志</label></div></div>
        <div className="terminal" ref={terminal} onScroll={handleTerminalScroll}>{visible.map((row) => <div className={`log-line ${row.stream}`} key={row.sequence}>
          <span>{String(row.sequence).padStart(6, "0")}</span><em>{row.step_code || "-"}</em><code>{row.text}</code>
        </div>)}</div>
        {!follow && unseenLogs > 0 && <button className="new-log-button" type="button" onClick={resumeFollowing}>
          <i className="fas fa-arrow-down" /> {unseenLogs} 批新日志，点击回到底部
        </button>}
      </section>
    </div>
  </>;
}
