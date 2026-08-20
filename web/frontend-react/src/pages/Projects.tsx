import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import api from "../api/client";
import type { Project } from "../types";

const emptyForm = {
  code: "", name: "", patient_name: "", patient_no: "", origin: "local",
  cloud_patient_username: "",
  normal_id: "", normal_path: "", tumor_id: "", tumor_path: "", received_at: "",
};

export default function Projects() {
  const [items, setItems] = useState<Project[]>([]);
  const [query, setQuery] = useState("");
  const [showForm, setShowForm] = useState(false);
  const [form, setForm] = useState(emptyForm);
  const [error, setError] = useState("");
  const [createMode, setCreateMode] = useState<"single" | "csv">("single");
  const [csvFile, setCsvFile] = useState<File | null>(null);
  const [csvResult, setCsvResult] = useState<any>(null);
  const [csvBusy, setCsvBusy] = useState(false);
  const load = () => api.get("/projects/", { params: { q: query } }).then((r) => setItems(r.data.items));
  useEffect(() => { void load(); }, []);
  const previousOptions = useMemo(() => items.map((p) => ({ id: p.id, label: `${p.code} · ${p.patient_name}` })), [items]);
  const [previous, setPrevious] = useState("");

  async function submit(event: React.FormEvent) {
    event.preventDefault(); setError("");
    try {
      await api.post("/projects/", {
        code: form.code, name: form.name, patient_name: form.patient_name,
        patient_no: form.patient_no, origin: form.origin,
        cloud_patient_username: form.cloud_patient_username,
        normal_sample: { sample_id: form.normal_id, local_path: form.normal_path, received_at: form.received_at || null },
        tumor_samples: [{ sample_id: form.tumor_id, local_path: form.tumor_path, received_at: form.received_at || null }],
        previous_project_ids: previous ? [previous] : [],
      });
      setForm(emptyForm); setPrevious(""); setShowForm(false); load();
    } catch (err: any) { setError(err.response?.data?.error || err.message); }
  }

  function downloadTemplate() {
    window.open("/api/projects/template.csv", "_blank", "noopener,noreferrer");
  }

  async function importCsv(validateOnly: boolean) {
    if (!csvFile) { setError("请先选择CSV文件"); return; }
    setCsvBusy(true); setError(""); setCsvResult(null);
    const payload = new FormData();
    payload.append("file", csvFile);
    payload.append("validate_only", String(validateOnly));
    try {
      const response = await api.post("/projects/import/", payload, { headers: { "Content-Type": "multipart/form-data" } });
      setCsvResult(response.data);
      if (!validateOnly && response.data.success) void load();
    } catch (err: any) {
      setError(err.response?.data?.error || err.message);
    } finally { setCsvBusy(false); }
  }

  return <>
    <div className="page-heading"><div><span className="eyebrow">PROJECT REGISTRY</span><h2>病例与分析项目</h2>
      <p>支持一个正常样本关联多个肿瘤项目，并关联患者历史分析。</p></div>
      <button className="button button-primary" onClick={() => setShowForm(true)}><i className="fas fa-plus" /> 创建项目</button>
    </div>
    <section className="portal-panel">
      <div className="panel-head"><div><h2>项目列表</h2><p>{items.length} 个未归档项目</p></div>
        <form className="project-search" onSubmit={(e) => { e.preventDefault(); load(); }}><i className="fas fa-search" />
          <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="患者、样本或项目编号" /></form></div>
      <div className="table-wrap"><table className="project-table"><thead><tr>
        <th>项目</th><th>患者</th><th>来源</th><th>Revision</th><th>状态</th><th>更新时间</th><th></th>
      </tr></thead><tbody>{items.map((p) => <tr key={p.id}>
        <td><b>{p.code}</b><small>{p.name}</small></td><td>{p.patient_name}<br /><small>{p.patient_no}</small></td>
        <td>{p.origin === "cloud" ? "云端" : "本地"}</td><td>R{p.revision}</td>
        <td><span className={`status-pill status-${p.status}`}>{p.status_label}</span></td>
        <td>{new Date(p.updated_at).toLocaleString()}</td>
        <td><Link className="icon-action" to={`/projects/${p.id}`} title="打开项目"><i className="fas fa-arrow-right" /></Link></td>
      </tr>)}</tbody></table></div>
    </section>
    {showForm && <div className="portal-modal-backdrop"><div className="portal-modal">
      <div className="panel-head"><div><h2>创建肿瘤-正常配对项目</h2><p>路径只保存在本地数据库</p></div>
        <button className="icon-action" onClick={() => setShowForm(false)}><i className="fas fa-times" /></button></div>
      <div className="create-mode-tabs"><button type="button" className={createMode === "single" ? "active" : ""} onClick={() => setCreateMode("single")}>单个创建</button><button type="button" className={createMode === "csv" ? "active" : ""} onClick={() => setCreateMode("csv")}>CSV批量创建</button></div>
      {createMode === "single" ? <form className="portal-form" onSubmit={submit}>
        {error && <div className="form-error">{error}</div>}
        <div className="form-grid">
          <label>项目编号<input required value={form.code} onChange={(e) => setForm({ ...form, code: e.target.value })} /></label>
          <label>项目名称<input required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></label>
          <label>患者姓名<input required value={form.patient_name} onChange={(e) => setForm({ ...form, patient_name: e.target.value })} /></label>
          <label>患者编号<input required value={form.patient_no} onChange={(e) => setForm({ ...form, patient_no: e.target.value })} /></label>
          <label>云端患者账号<input value={form.cloud_patient_username} onChange={(e) => setForm({ ...form, cloud_patient_username: e.target.value })} placeholder="用于自动同步报告和PDF" /></label>
          <label>创建来源<select value={form.origin} onChange={(e) => setForm({ ...form, origin: e.target.value })}><option value="local">本地</option><option value="cloud">云端同步</option></select></label>
          <label>上样/接收时间<input type="datetime-local" value={form.received_at} onChange={(e) => setForm({ ...form, received_at: e.target.value })} /></label>
          <label>正常样本编号<input required value={form.normal_id} onChange={(e) => setForm({ ...form, normal_id: e.target.value })} /></label>
          <label>正常样本FASTQ目录<input required value={form.normal_path} onChange={(e) => setForm({ ...form, normal_path: e.target.value })} /></label>
          <label>肿瘤样本编号<input required value={form.tumor_id} onChange={(e) => setForm({ ...form, tumor_id: e.target.value })} /></label>
          <label>肿瘤样本FASTQ目录<input required value={form.tumor_path} onChange={(e) => setForm({ ...form, tumor_path: e.target.value })} /></label>
          <label className="form-span">关联既往分析<select value={previous} onChange={(e) => setPrevious(e.target.value)}><option value="">不关联</option>{previousOptions.map((p) => <option value={p.id} key={p.id}>{p.label}</option>)}</select></label>
        </div>
        <div className="modal-actions"><button type="button" className="button button-outline" onClick={() => setShowForm(false)}>取消</button>
          <button className="button button-primary" type="submit">创建项目</button></div>
      </form> : <div className="portal-form csv-import-panel">
        {error && <div className="form-error">{error}</div>}
        <div className="csv-import-intro"><i className="fas fa-file-csv" /><div><b>批量项目CSV</b><p>先下载模板，填写node9上的FASTQ绝对路径；系统会逐行校验，不会上传FASTQ。</p></div></div>
        <button type="button" className="button button-outline" onClick={downloadTemplate}><i className="fas fa-download" /> 下载示例CSV</button>
        <label className="csv-file-picker"><span>选择CSV文件</span><input type="file" accept=".csv,text/csv" onChange={(event) => { setCsvFile(event.target.files?.[0] || null); setCsvResult(null); }} /><b>{csvFile?.name || "尚未选择文件"}</b></label>
        {csvResult && <div className="csv-result"><b>共 {csvResult.total} 行，成功 {csvResult.success}，失败 {csvResult.failed}</b><div>{csvResult.items.map((item: any) => <p className={item.status} key={`${item.row}-${item.project_code}`}><span>第 {item.row} 行 · {item.project_code || "未填写编号"}</span><em>{item.error || (item.status === "valid" ? "校验通过" : "创建成功")}</em></p>)}</div></div>}
        <div className="modal-actions"><button type="button" className="button button-outline" disabled={csvBusy} onClick={() => importCsv(true)}>仅校验</button><button type="button" className="button button-primary" disabled={csvBusy} onClick={() => importCsv(false)}>{csvBusy ? "处理中..." : "确认批量创建"}</button></div>
      </div>}
    </div></div>}
  </>;
}
