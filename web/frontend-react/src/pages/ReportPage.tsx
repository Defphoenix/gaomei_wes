import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import ReactECharts from "echarts-for-react";
import api from "../api/client";
import type { Artifact, Project, Variant } from "../types";

interface ReportData {
  project: Project;
  patient: { name: string; patient_no: string; metadata: Record<string, unknown> };
  samples: { sample_id: string; role: string }[];
  summary: { variant_count: number; pair_count: number; artifact_count: number };
  analysis_summary: {
    tmb?: Record<string, unknown>;
    manual_filter?: Record<string, unknown>;
    hla_binding_alleles?: string[];
    neoantigen_count?: number;
  };
  neoantigens: Record<string, unknown>[];
  germline: {
    summary?: Record<string, unknown>;
    candidates?: Record<string, unknown>[];
    release_status?: string;
  };
  educational_traits: {
    summary?: Record<string, unknown>;
    direct_traits?: Record<string, unknown>[];
    pgs_scores?: Record<string, unknown>[];
    release_status?: string;
  };
  report_metadata: { schema_version?: string; generated_at?: string | null };
  variants: Variant[];
  artifacts: Artifact[];
}

export default function ReportPage() {
  const { id = "" } = useParams();
  const [report, setReport] = useState<ReportData | null>(null);
  useEffect(() => { api.get(`/projects/${id}/report/`).then((r) => setReport(r.data)); }, [id]);
  if (!report) return <div className="portal-loading">正在生成患者报告视图...</div>;
  const genes = Object.entries(report.variants.reduce<Record<string, number>>((acc, row) => {
    acc[row.gene || "未注释"] = (acc[row.gene || "未注释"] || 0) + 1; return acc;
  }, {})).sort((a, b) => b[1] - a[1]).slice(0, 12);
  const option = {
    grid: { left: 45, right: 20, top: 20, bottom: 55 },
    xAxis: { type: "category", data: genes.map(([gene]) => gene), axisLabel: { rotate: 35 } },
    yAxis: { type: "value", minInterval: 1 },
    tooltip: { trigger: "axis" },
    series: [{ type: "bar", data: genes.map(([, count]) => count), itemStyle: { color: "#3978c5", borderRadius: [4, 4, 0, 0] } }],
  };
  const pdf = report.artifacts.find((a) => a.kind === "report_pdf");
  const tmb = report.analysis_summary?.tmb || {};
  const tmbValue = tmb.tmb_mutations_per_mb ?? tmb.tmb ?? "-";
  const hlaAlleles = report.analysis_summary?.hla_binding_alleles || [];
  const germlineCandidates = report.germline?.candidates || [];
  const directTraits = report.educational_traits?.direct_traits || [];
  const pgsScores = report.educational_traits?.pgs_scores || [];
  async function openPdf(artifact: Artifact, download: boolean) {
    const response = await api.post(`/artifacts/${artifact.id}/access/`, { download });
    window.open(response.data.url, "_blank");
  }
  return <div className="clinical-report">
    <div className="report-toolbar"><Link className="back-link" to={`/projects/${id}`}><i className="fas fa-arrow-left" /> 返回项目</Link>
      <div>{pdf?.can_download
        ? <button className="button button-primary" onClick={() => openPdf(pdf, true)}><i className="fas fa-download" /> 下载患者PDF</button>
        : pdf?.can_view
          ? <button className="button button-primary" onClick={() => openPdf(pdf, false)}><i className="fas fa-eye" /> 在线查看PDF</button>
          : null}</div></div>
    <header className="report-cover">
      <div><span>GOMICS · WHOLE EXOME SEQUENCING</span><h1>肿瘤全外显子组检测报告</h1>
        <p>报告内容来自当前患者的实际分析结果，不使用随机演示数据。</p></div>
      <aside><b>{report.project.code}</b><small>Revision R{report.project.revision}</small><span>{report.project.status_label}</span></aside>
    </header>
    <section className="report-patient-grid">
      <div><small>患者姓名</small><b>{report.patient.name}</b></div><div><small>患者编号</small><b>{report.patient.patient_no}</b></div>
      <div><small>分析样本</small><b>{report.samples.map((s) => s.sample_id).join(" / ")}</b></div><div><small>参考基因组</small><b>GRCh38</b></div>
    </section>
    <div className="report-metrics">
      <article><span>正式突变</span><b>{report.summary.variant_count}</b><small>reportable variants</small></article>
      <article><span>TMB</span><b>{String(tmbValue)}</b><small>mutations / Mb</small></article>
      <article><span>新抗原候选</span><b>{report.analysis_summary?.neoantigen_count ?? report.neoantigens.length}</b><small>candidate peptides</small></article>
      <article><span>数据版本</span><b>R{report.project.revision}</b><small>immutable revision</small></article>
    </div>
    <div className="report-content-grid">
      <section className="report-paper"><h2>基因分布</h2><ReactECharts option={option} style={{ height: 310 }} /></section>
      <section className="report-paper"><h2>报告说明</h2><p>当前表格仅包含流水线最终报告列表中的突变。中间过滤失败位点不会进入报告，也不会进入IGV小BAM。</p>
        <dl><dt>生成时间</dt><dd>{report.report_metadata?.generated_at ? new Date(report.report_metadata.generated_at).toLocaleString() : new Date(report.project.updated_at).toLocaleString()}</dd>
          <dt>审核状态</dt><dd>{report.project.status_label}</dd><dt>HLA-I</dt><dd>{hlaAlleles.join("、") || "未运行或无可用结果"}</dd>
          <dt>数据来源</dt><dd>node9 WES Agent 标准交付包</dd></dl></section>
    </div>
    <section className="report-paper"><div className="panel-head"><div><h2>最终突变总表</h2><p>{report.variants.length} 条实际结果</p></div>
      <Link className="button button-small button-outline" to={`/evidence/${id}`}>查看双 IGV</Link></div>
      <div className="table-wrap"><table className="project-table dense-table"><thead><tr>
        <th>基因</th><th>变异</th><th>转录本/外显子</th><th>功能</th><th>Tumor</th><th>Normal</th><th>TLOD</th><th>审核</th>
      </tr></thead><tbody>{report.variants.map((v) => <tr key={v.id}>
        <td><b>{v.gene || "-"}</b><small>{v.variant_type}</small></td><td>{v.chrom}:{v.pos}<br /><small>{v.ref}→{v.alt}</small></td>
        <td>{v.transcript || "-"}<br /><small>{v.exon || v.hgvsp || "-"}</small></td><td>{v.consequence || "-"}</td>
        <td>{v.tumor_dp ?? "-"}× · {v.tumor_af == null ? "-" : `${(v.tumor_af * 100).toFixed(2)}%`}</td>
        <td>{v.normal_dp ?? "-"}× · {v.normal_af == null ? "-" : `${(v.normal_af * 100).toFixed(2)}%`}</td>
        <td>{v.tlod ?? "-"}</td><td>{v.review_status}</td>
      </tr>)}</tbody></table></div>
    </section>
    {report.neoantigens.length > 0 && <section className="report-paper"><div className="panel-head"><div><h2>新抗原候选</h2>
      <p>展示交付包中的HLA结合预测结果，最终解释仍需人工审核</p></div></div>
      <div className="table-wrap"><table className="project-table dense-table"><thead><tr>
        <th>突变/基因</th><th>肽段</th><th>长度</th><th>HLA</th><th>亲和力</th><th>Rank</th>
      </tr></thead><tbody>{report.neoantigens.slice(0, 200).map((row, index) => <tr key={index}>
        <td>{String(row.gene ?? row.variant_id ?? row.mutation ?? "-")}</td>
        <td><b>{String(row.peptide ?? row.mutant_peptide ?? row.sequence ?? "-")}</b></td>
        <td>{String(row.length ?? row.peptide_length ?? "-")}</td>
        <td>{String(row.allele ?? row.hla_allele ?? "-")}</td>
        <td>{String(row.affinity ?? row.ic50 ?? row.prediction ?? "-")}</td>
        <td>{String(row.percentile_rank ?? row.rank ?? "-")}</td>
      </tr>)}</tbody></table></div></section>}
    {germlineCandidates.length > 0 && <section className="report-paper"><div className="panel-head"><div><h2>胚系遗传候选</h2>
      <p>来自配对正常样本HaplotypeCaller与统一注释结果，发布前必须由分析员复核</p></div></div>
      <div className="table-wrap"><table className="project-table dense-table"><thead><tr>
        <th>基因</th><th>变异</th><th>HGVS</th><th>ClinVar</th><th>遗传模式</th><th>发布状态</th>
      </tr></thead><tbody>{germlineCandidates.slice(0, 200).map((row, index) => <tr key={index}>
        <td><b>{String(row.gene ?? row.symbol ?? "-")}</b></td>
        <td>{String(row.chrom ?? row.CHROM ?? "-")}:{String(row.pos ?? row.POS ?? "-")} {String(row.ref ?? row.REF ?? "-")}→{String(row.alt ?? row.ALT ?? "-")}</td>
        <td>{String(row.hgvsc ?? row.HGVSc ?? "-")}<br /><small>{String(row.hgvsp ?? row.HGVSp ?? "-")}</small></td>
        <td>{String(row.clinvar_significance ?? row.clinical_significance ?? "-")}</td>
        <td>{String(row.inheritance ?? "-")}</td><td>待人工复核</td>
      </tr>)}</tbody></table></div></section>}
    {(directTraits.length > 0 || pgsScores.length > 0) && <section className="report-paper"><div className="panel-head"><div><h2>遗传特征科普</h2>
      <p>WES主动分型结果；不可评价位点不会按参考基因型处理，PGS不生成未经验证的风险等级</p></div></div>
      {directTraits.length > 0 && <div className="table-wrap"><table className="project-table dense-table"><thead><tr>
        <th>特征</th><th>位点</th><th>基因型</th><th>DP/GQ</th><th>状态</th><th>科普解释</th>
      </tr></thead><tbody>{directTraits.map((row, index) => <tr key={index}>
        <td><b>{String(row.trait_name_zh ?? "-")}</b></td><td>{String(row.gene ?? "-")} · {String(row.rsid ?? "-")}</td>
        <td>{String(row.genotype ?? "-")}</td><td>{String(row.depth ?? "-")}/{String(row.gq ?? "-")}</td>
        <td>{String(row.call_status ?? "-")}</td><td>{String(row.interpretation ?? "-")}</td>
      </tr>)}</tbody></table></div>}
      {pgsScores.length > 0 && <div className="table-wrap"><table className="project-table dense-table"><thead><tr>
        <th>性状</th><th>PGS ID</th><th>可调用位点</th><th>可调用率</th><th>原始分</th><th>解释状态</th>
      </tr></thead><tbody>{pgsScores.map((row, index) => <tr key={index}>
        <td><b>{String(row.trait_name_zh ?? "-")}</b></td><td>{String(row.score_id ?? "-")}</td>
        <td>{String(row.callable_loci ?? "-")}/{String(row.panel_loci ?? "-")}</td>
        <td>{row.call_rate == null || row.call_rate === "" ? "-" : `${(Number(row.call_rate) * 100).toFixed(1)}%`}</td>
        <td>{String(row.raw_score ?? "-")}</td><td>{String(row.interpretation_status ?? "-")}</td>
      </tr>)}</tbody></table></div>}
    </section>}
  </div>;
}
