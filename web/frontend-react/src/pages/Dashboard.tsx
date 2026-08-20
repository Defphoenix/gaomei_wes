import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import ReactECharts from "echarts-for-react";
import api from "../api/client";
import type { Job, Project } from "../types";

export default function Dashboard() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [jobs, setJobs] = useState<Job[]>([]);
  useEffect(() => {
    Promise.all([api.get("/projects/"), api.get("/jobs/")]).then(([p, j]) => {
      setProjects(p.data.items); setJobs(j.data.items);
    });
  }, []);
  const counts = useMemo(() => ({
    running: jobs.filter((j) => ["claimed", "running", "uploading"].includes(j.status)).length,
    review: projects.filter((p) => ["pending", "analyst_review", "admin_review"].includes(p.status)).length,
    failed: jobs.filter((j) => j.status === "failed").length,
    published: projects.filter((p) => p.status === "published").length,
  }), [jobs, projects]);
  const chart = {
    tooltip: { trigger: "item" },
    series: [{ type: "pie", radius: ["58%", "82%"], avoidLabelOverlap: true,
      label: { show: false }, data: [
        { name: "运行中", value: counts.running, itemStyle: { color: "#4b88df" } },
        { name: "待审核", value: counts.review, itemStyle: { color: "#d9772a" } },
        { name: "已发布", value: counts.published, itemStyle: { color: "#56a36c" } },
        { name: "失败", value: counts.failed, itemStyle: { color: "#c94c55" } },
      ] }],
  };
  return <>
    <div className="portal-welcome">
      <div><span className="eyebrow">LOCAL CLINICAL GENOMICS</span>
        <h2>分析、审核与报告都在这里完成</h2>
        <p>任务配置按 revision 固化；完整日志、最终突变和交付文件可追溯。</p></div>
      <Link to="/projects" className="button button-primary"><i className="fas fa-plus" /> 创建配对项目</Link>
    </div>
    <div className="metric-grid">
      {[
        ["项目总数", projects.length, "fa-folder-open", "soft-blue"],
        ["运行中", counts.running, "fa-spinner", "soft-purple"],
        ["待处理", counts.review, "fa-clipboard-check", "soft-orange"],
        ["失败任务", counts.failed, "fa-exclamation-triangle", "soft-red"],
      ].map(([label, value, icon, tone]) =>
        <article className={`metric-card ${tone}`} key={String(label)}>
          <div><span>{label}</span><strong>{value}</strong></div><i className={`fas ${icon}`} />
        </article>)}
    </div>
    <div className="dashboard-grid">
      <section className="portal-panel">
        <div className="panel-head"><div><h2>最近项目</h2><p>真实本地数据库数据</p></div><Link to="/projects">查看全部</Link></div>
        <div className="table-wrap"><table className="project-table"><thead><tr>
          <th>项目</th><th>患者</th><th>状态</th><th>进度</th><th></th>
        </tr></thead><tbody>{projects.slice(0, 6).map((project) => <tr key={project.id}>
          <td><b>{project.code}</b><small>{project.name}</small></td>
          <td>{project.patient_name}</td><td><span className={`status-pill status-${project.status}`}>{project.status_label}</span></td>
          <td>{project.job?.progress_percent || 0}%</td>
          <td><Link className="icon-action" to={`/projects/${project.id}`}><i className="fas fa-arrow-right" /></Link></td>
        </tr>)}</tbody></table></div>
      </section>
      <section className="portal-panel chart-panel">
        <div className="panel-head"><div><h2>任务状态</h2><p>最新任务分布</p></div></div>
        <ReactECharts option={chart} style={{ height: 250 }} />
        <div className="chart-legend"><span>运行 {counts.running}</span><span>审核 {counts.review}</span>
          <span>发布 {counts.published}</span><span>失败 {counts.failed}</span></div>
      </section>
    </div>
  </>;
}
