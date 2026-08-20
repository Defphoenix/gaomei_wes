#!/usr/bin/env python3
"""Render a Chinese, print-oriented WES PDF from the delivery report JSON."""

from __future__ import annotations

import argparse
import html
import json
from pathlib import Path


def esc(value) -> str:
    return html.escape(str(value if value not in (None, "") else "-"))


def pct(value) -> str:
    try:
        return f"{float(value) * 100:.2f}%"
    except (TypeError, ValueError):
        return "-"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report-json", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--company", default="高美医学检验")
    parser.add_argument("--logo", type=Path)
    args = parser.parse_args()
    try:
        from weasyprint import HTML
    except ImportError as exc:
        raise SystemExit("WeasyPrint is required. Recreate/update the main WES environment.") from exc

    data = json.loads(args.report_json.read_text(encoding="utf-8"))
    project = data.get("project", {})
    variants = data.get("variants", [])
    rows = "".join(
        "<tr>"
        f"<td>{esc(item.get('gene'))}</td>"
        f"<td>{esc(item.get('chrom'))}:{esc(item.get('pos'))}</td>"
        f"<td>{esc(item.get('ref'))}&gt;{esc(item.get('alt'))}</td>"
        f"<td>{esc(item.get('hgvsc'))}</td>"
        f"<td>{esc(item.get('hgvsp'))}</td>"
        f"<td>{pct(item.get('tumor_af'))}</td>"
        f"<td>{esc(item.get('tlod'))}</td>"
        "</tr>" for item in variants
    ) or "<tr><td colspan='7'>未检出符合当前报告规则的体细胞变异</td></tr>"
    logo = ""
    if args.logo and args.logo.exists():
        logo = f"<img class='logo' src='{args.logo.resolve().as_uri()}'>"
    tmb = data.get("summary", {}).get("tmb", {})
    tmb_value = tmb.get("tmb_mutations_per_mb", tmb.get("tmb", "-"))
    germline_candidates = data.get("germline", {}).get("candidates", [])
    germline_rows = "".join(
        "<tr>"
        f"<td>{esc(item.get('gene', item.get('symbol')))}</td>"
        f"<td>{esc(item.get('chrom', item.get('CHROM')))}:{esc(item.get('pos', item.get('POS')))}</td>"
        f"<td>{esc(item.get('hgvsc', item.get('HGVSc')))}</td>"
        f"<td>{esc(item.get('hgvsp', item.get('HGVSp')))}</td>"
        f"<td>{esc(item.get('clinvar_significance', item.get('clinical_significance')))}</td>"
        f"<td>{esc(item.get('inheritance'))}</td>"
        "</tr>" for item in germline_candidates[:50]
    ) or "<tr><td colspan='6'>没有进入自动候选表的胚系变异，或本模块未运行</td></tr>"
    educational = data.get("educational_traits", {})
    direct_traits = educational.get("direct_traits", [])
    direct_rows = "".join(
        "<tr>"
        f"<td>{esc(item.get('trait_name_zh'))}</td>"
        f"<td>{esc(item.get('gene'))} · {esc(item.get('rsid'))}</td>"
        f"<td>{esc(item.get('genotype'))}</td>"
        f"<td>{esc(item.get('depth'))}/{esc(item.get('gq'))}</td>"
        f"<td>{esc(item.get('call_status'))}</td>"
        f"<td>{esc(item.get('interpretation'))}</td>"
        "</tr>" for item in direct_traits
    ) or "<tr><td colspan='6'>本模块未运行或目标位点不可评价</td></tr>"
    pgs_scores = educational.get("pgs_scores", [])
    pgs_rows = "".join(
        "<tr>"
        f"<td>{esc(item.get('trait_name_zh'))}</td>"
        f"<td>{esc(item.get('score_id'))}</td>"
        f"<td>{esc(item.get('callable_loci'))}/{esc(item.get('panel_loci'))}</td>"
        f"<td>{pct(item.get('call_rate'))}</td>"
        f"<td>{esc(item.get('raw_score'))}</td>"
        f"<td>{esc(item.get('interpretation_status'))}</td>"
        "</tr>" for item in pgs_scores
    ) or "<tr><td colspan='6'>本模块未运行或没有可用评分</td></tr>"
    document = f"""<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'><style>
    @page {{ size:A4; margin:18mm 16mm 20mm; @bottom-center {{ content:'第 ' counter(page) ' 页 / 共 ' counter(pages) ' 页'; font-size:8pt; color:#68737c; }} }}
    * {{ box-sizing:border-box; }} body {{ font-family:'Noto Sans CJK SC','Source Han Sans SC','Microsoft YaHei',sans-serif; color:#20272c; font-size:9.5pt; }}
    header {{ display:flex; align-items:center; justify-content:space-between; border-bottom:2px solid #087f76; padding-bottom:10px; }}
    .logo {{ max-height:34px; max-width:120px; }} h1 {{ font-size:20pt; margin:14px 0 3px; }} h2 {{ font-size:12pt; margin:20px 0 8px; border-left:3px solid #087f76; padding-left:7px; }}
    .muted {{ color:#68737c; }} .meta {{ display:grid; grid-template-columns:repeat(2,1fr); border:1px solid #dfe4e7; }} .meta div {{ padding:8px 10px; border-bottom:1px solid #dfe4e7; }}
    .metric {{ display:flex; gap:12px; }} .metric div {{ flex:1; border:1px solid #dfe4e7; padding:10px; }} .metric strong {{ display:block; font-size:16pt; margin-top:4px; }}
    table {{ width:100%; border-collapse:collapse; font-size:8pt; }} th {{ background:#eef3f2; text-align:left; }} th,td {{ border:1px solid #dfe4e7; padding:5px; word-break:break-all; }}
    .notice {{ background:#f4f6f6; border-left:3px solid #2767a3; padding:8px 10px; margin-top:14px; }} .signatures {{ display:grid; grid-template-columns:1fr 1fr; gap:24px; margin-top:34px; }} .signature {{ border-top:1px solid #7d878d; padding-top:6px; color:#68737c; }}
    footer {{ margin-top:24px; font-size:8pt; color:#68737c; }}
    </style></head><body><header><div>{logo}<strong>{esc(args.company)}</strong></div><span class='muted'>报告编号 {esc(project.get('pair_id'))}</span></header>
    <h1>全外显子组体细胞变异分析报告</h1><p class='muted'>参考基因组 GRCh38 · 流程版本 {esc(project.get('pipeline_version'))}</p>
    <section class='meta'><div>患者姓名：<strong>{esc(project.get('patient_name'))}</strong></div><div>患者编号：<strong>{esc(project.get('patient_no'))}</strong></div><div>肿瘤样本：<strong>{esc(project.get('tumor_sample'))}</strong></div><div>正常样本：<strong>{esc(project.get('normal_sample'))}</strong></div></section>
    <h2>结果概览</h2><section class='metric'><div>报告变异<strong>{len(variants)}</strong></div><div>TMB（mut/Mb）<strong>{esc(tmb_value)}</strong></div><div>新抗原候选<strong>{esc(data.get('summary',{}).get('neoantigen_count',0))}</strong></div></section>
    <h2>报告突变</h2><table><thead><tr><th>基因</th><th>基因组位置</th><th>碱基改变</th><th>HGVSc</th><th>HGVSp</th><th>肿瘤AF</th><th>TLOD</th></tr></thead><tbody>{rows}</tbody></table>
    <h2>胚系遗传候选（待人工审核）</h2><table><thead><tr><th>基因</th><th>位置</th><th>HGVSc</th><th>HGVSp</th><th>ClinVar</th><th>遗传模式</th></tr></thead><tbody>{germline_rows}</tbody></table>
    <h2>遗传特征科普</h2><table><thead><tr><th>特征</th><th>位点</th><th>基因型</th><th>DP/GQ</th><th>状态</th><th>解释</th></tr></thead><tbody>{direct_rows}</tbody></table>
    <h2>小型PGS（仅原始分）</h2><table><thead><tr><th>性状</th><th>PGS ID</th><th>可调用位点</th><th>可调用率</th><th>原始分</th><th>状态</th></tr></thead><tbody>{pgs_rows}</tbody></table>
    <div class='notice'>遗传特征与PGS属于研究/科普内容。未覆盖或低质量位点不会按参考基因型处理；缺少祖源匹配参考分布时，不输出百分位或高、中、低风险等级。</div>
    <div class='notice'>本报告由配对肿瘤-正常 WES 流程生成。当前文件为分析完成后的待审核版本，正式发布状态及审核记录以报告平台为准。</div>
    <section class='signatures'><div class='signature'>生信分析员审核：</div><div class='signature'>管理员审核：</div></section>
    <footer>结果仅应结合样本质量、病理信息和经验证的临床知识库进行解释。</footer></body></html>"""
    args.output.parent.mkdir(parents=True, exist_ok=True)
    HTML(string=document, base_url=str(args.report_json.parent)).write_pdf(args.output)
    print(f"report_pdf={args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
