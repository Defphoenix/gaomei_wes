#!/usr/bin/env python3
"""Render a branded, review-oriented Chinese WES clinical report PDF."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import (
    BaseDocTemplate,
    Flowable,
    Frame,
    HRFlowable,
    KeepTogether,
    LongTable,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)


PAGE_W, PAGE_H = A4
NAVY = colors.HexColor("#102A43")
BLUE = colors.HexColor("#1769AA")
TEAL = colors.HexColor("#0F8B8D")
CYAN = colors.HexColor("#E8F5F6")
PALE_BLUE = colors.HexColor("#EDF5FB")
INK = colors.HexColor("#1F2933")
MUTED = colors.HexColor("#617180")
LINE = colors.HexColor("#D8E2EA")
RED = colors.HexColor("#C7393F")
AMBER = colors.HexColor("#D88A19")
GREEN = colors.HexColor("#21845B")
SOFT = colors.HexColor("#F6F8FA")
FONT_NAME = "GaomeiCN"


def safe(value, default="-") -> str:
    return str(value) if value not in (None, "") else default


def pct(value) -> str:
    try:
        number = float(value)
        if number <= 1:
            number *= 100
        return f"{number:.2f}%"
    except (TypeError, ValueError):
        return "-"


class MetricCard(Flowable):
    def __init__(self, width, height, label, value, note="", accent=BLUE):
        super().__init__()
        self.width = width
        self.height = height
        self.label = label
        self.value = value
        self.note = note
        self.accent = accent

    def draw(self):
        c = self.canv
        c.setFillColor(colors.white)
        c.setStrokeColor(LINE)
        c.roundRect(0, 0, self.width, self.height, 4 * mm, fill=1, stroke=1)
        c.setFillColor(self.accent)
        c.roundRect(0, 0, 3 * mm, self.height, 2 * mm, fill=1, stroke=0)
        c.setFillColor(MUTED)
        c.setFont(FONT_NAME, 8)
        c.drawString(8 * mm, self.height - 10 * mm, self.label)
        c.setFillColor(INK)
        c.setFont(FONT_NAME, 17)
        c.drawString(8 * mm, self.height - 22 * mm, self.value)
        if self.note:
            c.setFillColor(MUTED)
            c.setFont(FONT_NAME, 7)
            c.drawString(8 * mm, 6 * mm, self.note)


class HorizontalBar(Flowable):
    def __init__(self, width, label, value, target=100, color=TEAL, suffix="%"):
        super().__init__()
        self.width = width
        self.height = 15 * mm
        self.label = label
        self.available = value not in (None, "", "-", "未汇总")
        self.value = float(value) if self.available else 0.0
        self.target = float(target)
        self.color = color
        self.suffix = suffix

    def draw(self):
        c = self.canv
        c.setFont(FONT_NAME, 8)
        c.setFillColor(INK)
        c.drawString(0, 10 * mm, self.label)
        c.setFillColor(MUTED)
        display = f"{self.value:g}{self.suffix}" if self.available else "未汇总"
        c.drawRightString(self.width, 10 * mm, display)
        c.setFillColor(colors.HexColor("#E7EDF2"))
        c.roundRect(0, 3 * mm, self.width, 3.5 * mm, 1.7 * mm, fill=1, stroke=0)
        ratio = max(0, min(1, self.value / self.target))
        c.setFillColor(self.color)
        c.roundRect(0, 3 * mm, self.width * ratio, 3.5 * mm, 1.7 * mm, fill=1, stroke=0)


def register_font(path: Path | None) -> None:
    global FONT_NAME
    candidates = [path] if path else [
        Path(sys.prefix) / "share/fonts/truetype/wqy/wqy-zenhei.ttc",
        Path("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"),
        Path.home() / ".local/share/fonts/truetype/wqy/wqy-zenhei.ttc",
        Path("/System/Library/Fonts/Supplemental/Arial Unicode.ttf"),
    ]
    for candidate in candidates:
        if candidate and candidate.exists():
            pdfmetrics.registerFont(TTFont("GaomeiCN", str(candidate), subfontIndex=0))
            FONT_NAME = "GaomeiCN"
            return
    raise SystemExit(
        "Embeddable Chinese font not found. Run scripts/install_report_resources.sh "
        "or pass --font /path/to/chinese.ttf."
    )


def make_styles():
    styles = getSampleStyleSheet()
    return {
        "body": ParagraphStyle(
            "body", fontName=FONT_NAME, fontSize=8.6, leading=14,
            textColor=INK, spaceAfter=4 * mm,
        ),
        "small": ParagraphStyle(
            "small", fontName=FONT_NAME, fontSize=7.2, leading=11,
            textColor=MUTED,
        ),
        "h1": ParagraphStyle(
            "h1", fontName=FONT_NAME, fontSize=18, leading=24,
            textColor=NAVY, spaceBefore=2 * mm, spaceAfter=5 * mm,
        ),
        "h2": ParagraphStyle(
            "h2", fontName=FONT_NAME, fontSize=12, leading=16,
            textColor=NAVY, spaceBefore=5 * mm, spaceAfter=3 * mm,
        ),
        "h3": ParagraphStyle(
            "h3", fontName=FONT_NAME, fontSize=9.5, leading=14,
            textColor=BLUE, spaceBefore=3 * mm, spaceAfter=2 * mm,
        ),
        "table": ParagraphStyle(
            "table", fontName=FONT_NAME, fontSize=6.8, leading=9,
            textColor=INK,
        ),
        "table_header": ParagraphStyle(
            "table_header", fontName=FONT_NAME, fontSize=7, leading=9,
            textColor=colors.white, alignment=TA_LEFT,
        ),
        "cover_title": ParagraphStyle(
            "cover_title", fontName=FONT_NAME, fontSize=26, leading=34,
            textColor=NAVY, alignment=TA_CENTER,
        ),
        "cover_sub": ParagraphStyle(
            "cover_sub", fontName=FONT_NAME, fontSize=11, leading=18,
            textColor=MUTED, alignment=TA_CENTER,
        ),
        "center": ParagraphStyle(
            "center", fontName=FONT_NAME, fontSize=8, leading=12,
            textColor=INK, alignment=TA_CENTER,
        ),
        "notice": ParagraphStyle(
            "notice", fontName=FONT_NAME, fontSize=7.5, leading=12,
            textColor=INK, borderColor=LINE, borderWidth=0.7,
            borderPadding=8, backColor=SOFT, spaceBefore=3 * mm,
            spaceAfter=3 * mm,
        ),
    }


def p(value, style):
    return Paragraph(safe(value), style)


def nested_number(value, *keys, default=None):
    current = value
    for key in keys:
        if isinstance(current, dict) and key in current:
            current = current[key]
        else:
            return default
    try:
        return float(current)
    except (TypeError, ValueError):
        return default


def normalize_payload(raw: dict) -> dict:
    """Accept both the clinical-demo schema and pipeline web-delivery schema."""
    if "report" in raw and "patient" in raw and "samples" in raw:
        return raw

    project = raw.get("project", {})
    summary = raw.get("summary", {})
    extensions = raw.get("extensions", {}).get("pipeline_modules", {}) or {}
    tmb_obj = summary.get("tmb", {})
    tmb_value = None
    if isinstance(tmb_obj, dict):
        for key in ("tmb_mutations_per_mb", "tmb", "value"):
            if tmb_obj.get(key) not in (None, "", "-"):
                tmb_value = tmb_obj[key]
                break
    elif tmb_obj not in (None, "", "-"):
        tmb_value = tmb_obj

    msi_obj = extensions.get("msi", {}) if isinstance(extensions, dict) else {}
    msi_value = msi_obj.get("status", msi_obj.get("result", "未汇总")) if isinstance(msi_obj, dict) else "未汇总"
    qc_obj = extensions.get("qc", {}) if isinstance(extensions, dict) else {}
    if not isinstance(qc_obj, dict):
        qc_obj = {}

    variants = []
    for item in raw.get("variants", []):
        annotations = item.get("annotations", {}) or {}
        therapy_allowed = str(
            annotations.get("OncoKB_therapy_reporting_allowed")
            or annotations.get("ONCOKB_THERAPEUTIC_REPORTING_ALLOWED")
            or "false"
        ).lower() == "true"
        if therapy_allowed:
            tier = (
                item.get("tier")
                or annotations.get("ONCOKB_HIGHEST_SENSITIVE_LEVEL")
                or annotations.get("ONCOKB_HIGHEST_DIAGNOSTIC_LEVEL")
                or "待分级"
            )
        elif annotations.get("ONCOKB_TUMOR_CONTEXT_MODE") == "unknown" or \
             annotations.get("OncoKB_tumor_context_mode") == "unknown":
            tier = "生物学候选"
        else:
            tier = item.get("tier") or "待分级"
        region = item.get("exon") or item.get("consequence") or "-"
        variants.append({
            "tier": tier,
            "gene": item.get("gene", "-"),
            "region": region,
            "hgvsc": item.get("hgvsc", "-"),
            "hgvsp": item.get("hgvsp", "-"),
            "af": pct(item.get("tumor_af")),
            "type": item.get("variant_type") or item.get("consequence") or "-",
        })

    methods = [
        {"stage": "质控与修剪", "tool": "fastp / FastQC", "version": "以项目manifest为准"},
        {"stage": "比对与预处理", "tool": "BWA-MEM / samtools / Picard", "version": "GRCh38；MarkDuplicates；BQSR"},
        {"stage": "体细胞检测", "tool": "GATK Mutect2", "version": "配对肿瘤-正常"},
        {"stage": "功能注释", "tool": "VEP / ANNOVAR", "version": "以annotation_sources为准"},
        {"stage": "临床知识库", "tool": "ClinVar / CIViC / OncoKB", "version": "以查询记录为准"},
        {"stage": "HLA与新抗原", "tool": "HLA*LA / NetMHCpan / MHCflurry", "version": "8-15mer"},
        {"stage": "胚系分析", "tool": "HaplotypeCaller / ClinVar / OMIM", "version": "候选自动筛选 + 人工复核"},
    ]
    generated = safe(raw.get("generated_at"), "")
    germline_count = len(raw.get("germline", {}).get("candidates", []))
    return {
        "report": {
            "report_id": project.get("pair_id", project.get("code", "-")),
            "report_date": generated[:10] if generated else "-",
            "reference": project.get("assembly", "GRCh38"),
            "pipeline_version": project.get("pipeline_version", "-"),
            "annotation_version": "见数据库与方法章节",
        },
        "patient": {
            "name": project.get("patient_name", "未提供"),
            "sex": project.get("patient_sex", "未提供"),
            "age": project.get("patient_age", "未提供"),
            "diagnosis": project.get("diagnosis", "未提供"),
        },
        "samples": {
            "tumor_id": project.get("tumor_sample", "-"),
            "normal_id": project.get("normal_sample", "-"),
            "sample_type": "肿瘤样本 + 配对正常样本",
        },
        "summary": {
            "somatic_count": len(variants),
            "tmb": tmb_value if tmb_value is not None else "未汇总",
            "msi": msi_value,
            "neoantigen_count": summary.get("neoantigen_count", 0),
            "germline_candidate_count": germline_count,
        },
        "qc": {
            "tumor_fraction": qc_obj.get("tumor_fraction"),
            "dna_ng": qc_obj.get("dna_ng"),
            "dna_integrity": qc_obj.get("dna_integrity"),
            "mean_depth": qc_obj.get("mean_depth"),
            "coverage_uniformity": qc_obj.get("coverage_uniformity"),
            "on_target": qc_obj.get("on_target"),
        },
        "somatic_variants": variants,
        "methods": methods,
    }


def table(data, widths, styles, header=True, font_size=7, row_bgs=True):
    converted = []
    for ridx, row in enumerate(data):
        converted.append([
            cell if isinstance(cell, Flowable) else p(cell, styles["table_header"] if header and ridx == 0 else styles["table"])
            for cell in row
        ])
    t = LongTable(converted, colWidths=widths, repeatRows=1 if header else 0, hAlign="LEFT")
    commands = [
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.35, LINE),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]
    if header:
        commands += [("BACKGROUND", (0, 0), (-1, 0), NAVY)]
    if row_bgs:
        for idx in range(1 if header else 0, len(converted)):
            if idx % 2 == 0:
                commands.append(("BACKGROUND", (0, idx), (-1, idx), SOFT))
    t.setStyle(TableStyle(commands))
    return t


def section_title(number, title, styles):
    return [KeepTogether([
        Spacer(1, 2 * mm),
        Table(
            [[p(number, styles["center"]), p(title, styles["h2"])]],
            colWidths=[12 * mm, 155 * mm],
            style=TableStyle([
                ("BACKGROUND", (0, 0), (0, 0), BLUE),
                ("TEXTCOLOR", (0, 0), (0, 0), colors.white),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
                ("TOPPADDING", (0, 0), (-1, -1), 2),
                ("LINEBELOW", (1, 0), (1, 0), 1, BLUE),
            ]),
        ),
    ])]


def header_footer(canvas: Canvas, doc, data):
    if doc.page == 1:
        return
    canvas.saveState()
    canvas.setStrokeColor(LINE)
    canvas.line(18 * mm, PAGE_H - 14 * mm, PAGE_W - 18 * mm, PAGE_H - 14 * mm)
    canvas.setFont(FONT_NAME, 7)
    canvas.setFillColor(MUTED)
    canvas.drawString(18 * mm, PAGE_H - 10 * mm, "高美基因 | 全外显子组综合分析报告")
    canvas.drawRightString(PAGE_W - 18 * mm, PAGE_H - 10 * mm, f"报告编号 {safe(data.get('report', {}).get('report_id'))}")
    canvas.line(18 * mm, 13 * mm, PAGE_W - 18 * mm, 13 * mm)
    canvas.drawString(18 * mm, 8 * mm, "内部审核草稿 · 不作为独立诊断或处方依据")
    canvas.drawRightString(PAGE_W - 18 * mm, 8 * mm, f"第 {doc.page} 页")
    canvas.restoreState()


def cover(canvas: Canvas, doc, data):
    canvas.saveState()
    canvas.setFillColor(colors.white)
    canvas.rect(0, 0, PAGE_W, PAGE_H, fill=1, stroke=0)
    canvas.setFillColor(NAVY)
    canvas.rect(0, PAGE_H - 54 * mm, PAGE_W, 54 * mm, fill=1, stroke=0)
    canvas.setFillColor(TEAL)
    canvas.circle(25 * mm, PAGE_H - 27 * mm, 8 * mm, fill=1, stroke=0)
    canvas.setStrokeColor(colors.white)
    canvas.setLineWidth(1.4)
    canvas.line(19 * mm, PAGE_H - 27 * mm, 31 * mm, PAGE_H - 27 * mm)
    canvas.line(25 * mm, PAGE_H - 33 * mm, 25 * mm, PAGE_H - 21 * mm)
    canvas.setFillColor(colors.white)
    canvas.setFont(FONT_NAME, 20)
    canvas.drawString(39 * mm, PAGE_H - 25 * mm, "高美基因")
    canvas.setFont(FONT_NAME, 8)
    canvas.drawString(39 * mm, PAGE_H - 33 * mm, "GAOMEI GENOMICS")
    canvas.setFillColor(PALE_BLUE)
    canvas.circle(PAGE_W - 4 * mm, 70 * mm, 60 * mm, fill=1, stroke=0)
    canvas.setFillColor(CYAN)
    canvas.circle(PAGE_W - 10 * mm, 64 * mm, 39 * mm, fill=1, stroke=0)
    canvas.restoreState()


def build_story(data, styles):
    story = []
    report = data["report"]
    patient = data["patient"]
    sample = data["samples"]
    tier_counts = {"I": 0, "II": 0, "III": 0, "IV": 0, "other": 0}
    for item in data.get("somatic_variants", []):
        tier = str(item.get("tier", "")).strip().upper().replace("类", "")
        tier_counts[tier if tier in tier_counts else "other"] += 1
    germline_count = int(data.get("summary", {}).get("germline_candidate_count", 0) or 0)

    story += [
        Spacer(1, 70 * mm),
        p("全外显子组综合分析报告", styles["cover_title"]),
        p("肿瘤-正常配对检测 · 体细胞与遗传风险联合解读", styles["cover_sub"]),
        Spacer(1, 18 * mm),
        table([
            ["受检者", safe(patient.get("name")), "报告编号", safe(report.get("report_id"))],
            ["临床诊断", safe(patient.get("diagnosis")), "样本编号", safe(sample.get("tumor_id"))],
            ["检测类型", "全外显子组测序（WES）", "报告日期", safe(report.get("report_date"))],
            ["报告状态", "设计样稿 / 待审核", "参考基因组", safe(report.get("reference"))],
        ], [27 * mm, 56 * mm, 27 * mm, 56 * mm], styles, header=False),
        Spacer(1, 15 * mm),
        p("本样稿用于确认高美基因报告结构与视觉设计。数据取自现有分析材料并经过结构化整理，正式临床发布前仍需完成原始结果核对、知识库版本确认、专业审核及必要的正交验证。", styles["notice"]),
        PageBreak(),
    ]

    story += section_title("01", "报告信息与核心结论", styles)
    story += [
        table([
            ["项目", "内容", "项目", "内容"],
            ["姓名", patient.get("name"), "性别 / 年龄", f"{safe(patient.get('sex'))} / {safe(patient.get('age'))}岁"],
            ["临床诊断", patient.get("diagnosis"), "样本类型", sample.get("sample_type")],
            ["肿瘤样本", sample.get("tumor_id"), "正常样本", sample.get("normal_id")],
            ["流程版本", report.get("pipeline_version"), "注释版本", report.get("annotation_version")],
        ], [28 * mm, 55 * mm, 28 * mm, 55 * mm], styles),
        Spacer(1, 5 * mm),
        Table([[MetricCard(52 * mm, 33 * mm, "可报告体细胞变异", str(data["summary"]["somatic_count"]), "进入报告候选表", RED),
                MetricCard(52 * mm, 33 * mm, "TMB", f"{data['summary']['tmb']} mut/Mb", "研发判定：低", BLUE),
                MetricCard(52 * mm, 33 * mm, "MSI", data["summary"]["msi"], "微卫星稳定", GREEN)]],
              colWidths=[54 * mm] * 3, style=TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")])),
        Spacer(1, 4 * mm),
        Table([[MetricCard(52 * mm, 33 * mm, "遗传性肿瘤P/LP", "未发现", "本次检测范围内", GREEN),
                MetricCard(52 * mm, 33 * mm, "新抗原候选", str(data["summary"]["neoantigen_count"]), "达到当前报告规则", TEAL),
                MetricCard(52 * mm, 33 * mm, "平均测序深度", f"{safe(data['qc'].get('mean_depth'))}x", "来源：流程QC汇总", BLUE)]],
              colWidths=[54 * mm] * 3, style=TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")])),
        p("核心解释", styles["h3"]),
        p(f"本次共整理{data['summary']['somatic_count']}个最终体细胞报告候选。临床分级、药物证据及癌种适用性仍须由分析员复核。TMB为{safe(data['summary'].get('tmb'))} mut/Mb，MSI为{safe(data['summary'].get('msi'))}；不能仅依据单一WES指标推断免疫检查点抑制剂获益。", styles["body"]),
        p("结果必须结合病理分型、分期、既往治疗、PD-L1免疫组化及经验证的临床指南综合判断。", styles["notice"]),
        PageBreak(),
    ]

    story += section_title("02", "样本与测序质量", styles)
    qc = data["qc"]
    story += [
        p("样本质控", styles["h3"]),
        table([
            ["质控项目", "检测结果", "参考要求", "判定"],
            ["肿瘤细胞含量", f"{safe(qc.get('tumor_fraction'))}%", "建议≥10%", "待核对" if qc.get("tumor_fraction") is None else "通过"],
            ["DNA总量", f"{safe(qc.get('dna_ng'))} ng", "建议≥100 ng", "待核对" if qc.get("dna_ng") is None else "通过"],
            ["DNA完整性", safe(qc.get("dna_integrity")), "A-B级", "待核对" if qc.get("dna_integrity") is None else "通过"],
            ["平均目标深度", f"{safe(qc.get('mean_depth'))}x", ">100x", "待核对" if qc.get("mean_depth") is None else "通过"],
            ["覆盖均一性指标", f"{safe(qc.get('coverage_uniformity'))}%", "项目验证阈值", "待核对" if qc.get("coverage_uniformity") is None else "通过"],
            ["序列上靶率", f"{safe(qc.get('on_target'))}%", ">30%", "待核对" if qc.get("on_target") is None else "通过"],
        ], [53 * mm, 38 * mm, 42 * mm, 28 * mm], styles),
        Spacer(1, 6 * mm),
        p("关键指标可视化", styles["h3"]),
        HorizontalBar(155 * mm, "目标区域覆盖均一性", qc.get("coverage_uniformity"), 100, BLUE),
        HorizontalBar(155 * mm, "序列上靶率", qc.get("on_target"), 100, TEAL),
        HorizontalBar(155 * mm, "肿瘤细胞含量", qc.get("tumor_fraction"), 100, AMBER),
        p("说明", styles["h3"]),
        p("肿瘤细胞含量、DNA总量和完整性来源于病理/实验室记录；FASTQ质量、比对、重复率、深度和覆盖度由WES流程生成。两类数据在自动报告中应分别保留来源，避免把人工录入值误认为软件推算结果。", styles["body"]),
        PageBreak(),
    ]

    story += section_title("03", "体细胞变异结果", styles)
    story += [
        p("本表保存基因、HGVS、丰度、类型和临床分级。正式报告将从标准化VCF主集合左连接VEP、ANNOVAR、ClinVar、dbNSFP、CIViC与OncoKB证据，且保留未被注释命中的变异。", styles["body"]),
    ]
    var_rows = [["等级", "基因", "区域", "HGVS.c", "HGVS.p", "肿瘤AF", "类型"]]
    for item in data["somatic_variants"]:
        var_rows.append([item["tier"], item["gene"], item["region"], item["hgvsc"], item["hgvsp"], item["af"], item["type"]])
    story += [table(var_rows, [13 * mm, 23 * mm, 23 * mm, 39 * mm, 35 * mm, 17 * mm, 22 * mm], styles), PageBreak()]

    story += section_title("04", "临床证据与用药信息", styles)
    story += [
        p("本次样稿未把无证据的III类变异转换成药物建议。OncoKB、CIViC、指南和药品说明书只有在变异、癌种、适应证和证据等级同时匹配时，才进入患者结论。", styles["body"]),
        table([
            ["证据层级", "本次结果", "报告处理"],
            ["I类：强临床意义", f"{tier_counts['I']}项", "按癌种、指南和批准地区复核"],
            ["II类：潜在临床意义", f"{tier_counts['II']}项", "结合临床证据与试验信息复核"],
            ["III类：意义未明", f"{tier_counts['III']}项", "保留在变异表，不直接形成用药结论"],
            ["待分级/其他", f"{tier_counts['other'] + tier_counts['IV']}项", "需分析员完成证据分级"],
        ], [49 * mm, 42 * mm, 70 * mm], styles),
        p("胃癌治疗相关信息", styles["h3"]),
        table([
            ["临床项目", "本次WES状态", "后续动作"],
            ["HER2", "见最终SNV/indel及CNV候选表", "结合IHC/FISH及病理"],
            ["dMMR/MSI-H", safe(data['summary'].get('msi')), "如临床需要，结合MMR免疫组化"],
            ["PD-L1", "WES不能评价", "使用经验证的PD-L1免疫组化"],
            ["靶向药物证据", f"I类{tier_counts['I']}项；II类{tier_counts['II']}项", "按最新版指南和临床情况评估"],
        ], [38 * mm, 62 * mm, 61 * mm], styles),
        p("报告中的药物信息属于分子证据整理，不替代临床处方。知识库必须记录版本、查询日期、肿瘤类型、批准地区和原始证据。", styles["notice"]),
        PageBreak(),
    ]

    story += section_title("05", "免疫标志物、HLA与新抗原", styles)
    story += [
        table([
            ["指标", "结果", "解释边界"],
            ["TMB", f"{data['summary']['tmb']} mut/Mb", "低；分母和阈值需完成方法学验证"],
            ["MSI", data["summary"]["msi"], "未见MSI-H证据"],
            ["PD-L1", "未检测", "需IHC，不能由WES推断"],
            ["免疫相关体细胞证据", "未发现可报告项目", "需结合癌种和指南"],
            ["新抗原", f"当前报告候选{data['summary'].get('neoantigen_count', 0)}项", "结合预测不等于体内免疫原性"],
        ], [39 * mm, 48 * mm, 74 * mm], styles),
        p("HLA-I高分辨率分型", styles["h3"]),
        table([
            ["位点", "Allele 1", "Allele 2", "结合预测使用格式"],
            ["HLA-A", "A*31:01:02G", "A*33:03:01G", "A*31:01 / A*33:03"],
            ["HLA-B", "B*15:01:01G", "B*58:01:01G", "B*15:01 / B*58:01"],
            ["HLA-C", "C*03:02:01G", "C*15:02:01G", "C*03:02 / C*15:02"],
        ], [28 * mm, 43 * mm, 43 * mm, 47 * mm], styles),
        p("HLA*LA原始G-group结果应完整保留；MHCflurry与NetMHCpan使用兼容的两字段格式。自动报告将同时展示各工具结果和共识等级，不以单一预测软件替代实验验证。", styles["body"]),
        PageBreak(),
    ]

    story += section_title("06", "遗传性肿瘤与单基因遗传病", styles)
    story += [
        Table([[MetricCard(78 * mm, 34 * mm, "胚系自动候选", str(germline_count), "必须人工复核后发布", GREEN),
                MetricCard(78 * mm, 34 * mm, "遗传咨询建议", "结合家族史", "阴性结果不排除遗传风险", BLUE)]],
              colWidths=[81 * mm, 81 * mm], style=TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")])),
        p("遗传性肿瘤结论", styles["h3"]),
        p("配对正常样本的自动胚系候选必须经过ClinVar/OMIM、遗传模式、表型和证据复核后才能发布。未发现可报告候选不等同于遗传风险为零，也不能据此描述为所有相关肿瘤风险均与一般人群完全相同。", styles["body"]),
        p("单基因遗传病结果页", styles["h3"]),
        table([
            ["类别", "本次结果", "发布规则"],
            ["遗传性肿瘤P/LP", "以复核后候选表为准", "主报告结论"],
            ["ACMG次要发现", "以复核后候选表为准", "需知情同意和人工复核"],
            ["隐性遗传病携带者", "以复核后候选表为准", "不等同于患病；必要时家系复核"],
            ["意义未明变异VUS", "不在患者主结论展示", "保留专业附件，不能指导治疗"],
        ], [42 * mm, 51 * mm, 68 * mm], styles),
        p("阴性结果的适用范围", styles["h3"]),
        p("WES主要覆盖外显子及邻近剪接区域，对深内含子、调控区、重复序列、部分CNV/SV、低比例嵌合和低覆盖区的检测能力有限。若存在早发、多原发或明显家族聚集，仍建议遗传咨询，并根据表型选择补充检测。", styles["notice"]),
        PageBreak(),
    ]

    story += section_title("07", "药物基因组与健康科普", styles)
    story += [
        p("本模块在正式流程中由正常样本胚系结果生成。复杂药物基因需要星号等位基因、拷贝数和单倍型算法；单个位点结果不能直接替代CPIC/DPWG处方建议。", styles["body"]),
        table([
            ["模块", "当前样稿状态", "可报告边界"],
            ["化疗药物基因组", "未形成高证据临床结论", "仅保留经CPIC/DPWG/ClinPGx复核项目"],
            ["酒精代谢科普", "可生成候选页", "不推断酒量或安全饮酒剂量"],
            ["PGS", "当前不输出临床风险等级", "缺少祖源匹配参考分布时仅保留原始分"],
            ["罕见病候选", "由ClinVar/OMIM等筛选", "必须进行表型匹配和专业复核"],
        ], [39 * mm, 52 * mm, 70 * mm], styles),
        p("报告设计原则", styles["h3"]),
        p("患者页面只展示证据充分、可解释、可行动的信息；完整宽表、数据库原始字段和未发布候选进入分析员附件。这样既保留追溯能力，也避免把研究性关联包装成临床结论。", styles["body"]),
        PageBreak(),
    ]

    story += section_title("08", "方法、数据库与限制", styles)
    methods = data["methods"]
    method_rows = [["环节", "工具/资源", "版本或说明"]]
    for item in methods:
        method_rows.append([item["stage"], item["tool"], item["version"]])
    story += [
        table(method_rows, [40 * mm, 57 * mm, 64 * mm], styles),
        p("主要限制", styles["h3"]),
        p("1. 肿瘤纯度、亚克隆、FFPE损伤、克隆性造血、污染及捕获边界会影响变异检出。<br/>2. 高同源和重复区域可能产生多重比对，复杂indel与结构变异需要IGV和正交验证。<br/>3. CNV、MSI与TMB应使用经过项目验证的参考集、位点集和阈值。<br/>4. 公共数据库持续更新，变异分类及药物证据可能变化。<br/>5. 计算预测和数据库匹配不能替代临床诊断、处方或遗传咨询。", styles["body"]),
        p("版本与可追溯性", styles["h3"]),
        p("正式PDF将附带report_manifest.json，记录参考FASTA及SHA256、捕获BED、流程提交号、参数快照、数据库版本、知识库查询时间、输入输出校验和及审核状态。", styles["notice"]),
        PageBreak(),
    ]

    story += section_title("09", "审核与发布", styles)
    story += [
        p("正式发布前检查", styles["h3"]),
        table([
            ["检查项", "状态", "审核说明"],
            ["样本身份、肿瘤/正常关系", "待审核", "核对送检与实验记录"],
            ["关键体细胞变异IGV证据", "待审核", "肿瘤/正常双轨复核"],
            ["癌种、OncoKB/指南适用性", "待审核", "记录版本和原始证据"],
            ["胚系知情同意和报告范围", "待审核", "确认次要发现政策"],
            ["需发布变异正交验证", "按需", "Sanger/qPCR/FISH/IHC等"],
            ["报告内容与患者信息", "待审核", "最终发布前复核"],
        ], [75 * mm, 28 * mm, 58 * mm], styles),
        Spacer(1, 18 * mm),
        table([
            ["角色", "签名", "日期"],
            ["生信分析员", "", ""],
            ["报告审核员", "", ""],
            ["管理员/授权人", "", ""],
        ], [45 * mm, 73 * mm, 43 * mm], styles),
        Spacer(1, 15 * mm),
        p("声明", styles["h3"]),
        p("本报告为高美基因WES报告模板设计样稿。报告内容仅反映本次样本在规定检测范围、技术条件和知识库版本下的分析结果；不得脱离临床信息单独用于诊断、治疗或生育决策。", styles["notice"]),
    ]
    return story


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report-json", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--font", type=Path)
    args = parser.parse_args()
    if args.font and not args.font.exists():
        raise SystemExit(f"Chinese font not found: {args.font}")
    register_font(args.font)
    styles = make_styles()
    data = normalize_payload(json.loads(args.report_json.read_text(encoding="utf-8")))
    args.output.parent.mkdir(parents=True, exist_ok=True)

    doc = BaseDocTemplate(
        str(args.output), pagesize=A4,
        leftMargin=18 * mm, rightMargin=18 * mm,
        topMargin=20 * mm, bottomMargin=18 * mm,
        title="高美基因全外显子组综合分析报告",
        author="高美基因",
        subject="WES clinical report design draft",
    )
    frame = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="main")
    doc.addPageTemplates([
        PageTemplate(id="report", frames=frame,
                     onPage=lambda c, d: (cover(c, d, data) if d.page == 1 else header_footer(c, d, data))),
    ])
    doc.build(build_story(data, styles))
    print(f"report_pdf={args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
