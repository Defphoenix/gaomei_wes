#!/usr/bin/env python3
"""Render a conservative Stage1B dbNSFP validation report."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def load(path: Path | None) -> dict:
    if not path or not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--diagnostic", required=True, type=Path)
    parser.add_argument("--preflight", type=Path)
    parser.add_argument("--metadata", type=Path)
    parser.add_argument("--fixture-report", type=Path)
    parser.add_argument("--random-query-report", type=Path)
    parser.add_argument("--real-project-report", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    diagnostic = load(args.diagnostic)
    preflight = load(args.preflight)
    metadata = load(args.metadata)
    stage = diagnostic.get("status", "BLOCKED_RESOURCE_FORMAT")
    reason = diagnostic.get("blocking_reason", "DBNSFP_HEADER_BODY_SCHEMA_MISMATCH_SUSPECTED")
    schema = diagnostic.get("schema", {})
    txt = diagnostic.get("txt", {})
    idx = diagnostic.get("idx", {})
    lines = [
        "# Stage1B dbNSFP 4.7c 资源与真实项目验收报告",
        "",
        f"- 阶段状态：`{stage}`",
        f"- 阻塞原因：`{reason}`",
        "",
        "## 资源路线",
        "",
        "本报告只允许两条互斥路线：`ANNOVAR_PREPROCESSED_DBNSFP` 或 `EXTERNAL_DBNSFP`。当前按路线A验收；若官方ANNOVAR资源无法获得，不得把原始dbNSFP发行文件伪装成ANNOVAR protocol。",
        f"- ANNOVAR版本：`{diagnostic.get('provenance', {}).get('annovar_version', '未提供')}`",
        f"- 来源：`{diagnostic.get('provenance', {}).get('source', '未提供')}`",
        f"- 下载命令：`{diagnostic.get('provenance', {}).get('download_command', '未提供')}`",
        f"- txt/idx同批确认：`{diagnostic.get('provenance', {}).get('txt_idx_same_download_confirmed', False)}`",
        f"- staging元数据：`{args.metadata if args.metadata else '未提供'}`",
        "",
        "## 新旧资源摘要",
        "",
        f"- TXT：`{txt.get('path', '未提供')}`，大小 `{txt.get('size', '未提供')}`，SHA256 `{txt.get('sha256', '未提供')}`",
        f"- IDX：`{idx.get('path', '未提供')}`，大小 `{idx.get('size', '未提供')}`，SHA256 `{idx.get('sha256', '未提供')}`",
        f"- 新TXT/IDX元数据：`{json.dumps(metadata, ensure_ascii=False) if metadata else '未提供'}`",
        "",
        "## 字节与正文列数诊断",
        "",
        f"- header_field_count：`{schema.get('header_field_count', '未提供')}`",
        f"- data_field_count_min：`{schema.get('data_field_count_min', '未提供')}`",
        f"- data_field_count_max：`{schema.get('data_field_count_max', '未提供')}`",
        f"- data_field_count_mode：`{schema.get('data_field_count_mode', '未提供')}`",
        f"- malformed_row_count：`{schema.get('malformed_row_count', '未提供')}`",
        f"- sampled_row_count：`{schema.get('sampled_row_count', '未提供')}`",
        f"- full_scan_row_count：`{schema.get('full_scan_row_count', '未完成')}`",
        f"- 字段数分布：`{json.dumps(schema.get('row_field_count_distribution', {}), ensure_ascii=False)}`",
        f"- 染色体抽样数：`{schema.get('chromosome_sample_count', '未提供')}`",
        f"- 目标字段检查：`{json.dumps(schema.get('target_field_validation', {}), ensure_ascii=False)}`",
        "",
        "## 预检与后续验收",
        "",
        f"- 预检JSON：`{args.preflight if args.preflight else '未提供'}`",
        f"- fixture报告：`{args.fixture_report if args.fixture_report else '未完成'}`",
        f"- 随机坐标查询报告：`{args.random_query_report if args.random_query_report else '未完成'}`",
        f"- 真实168变异项目报告：`{args.real_project_report if args.real_project_report else '未完成'}`",
        "- 只有格式、索引、fixture、随机查询、真实项目、字段命中和转录本对齐全部通过后，才能将阶段1B改为PASS。",
        "- 当前不得修改旧TXT表头、不得复制其他文件表头、不得复用旧IDX配新TXT。",
        "",
    ]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(lines), encoding="utf-8")
    print(f"report={args.output}")
    return 0 if stage == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
