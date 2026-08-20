#!/usr/bin/env python3
"""Compare annotation tables before/after an optional database integration."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path


def read_table(path: Path) -> tuple[list[str], dict[str, dict[str, str]], list[str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        fields = list(reader.fieldnames or [])
        rows: dict[str, dict[str, str]] = {}
        duplicates: list[str] = []
        for row in reader:
            key = row.get("variant_key", "")
            if key in rows:
                duplicates.append(key)
            rows[key] = row
    return fields, rows, duplicates


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--before", required=True, type=Path)
    parser.add_argument("--after", required=True, type=Path)
    parser.add_argument("--output-json", required=True, type=Path)
    parser.add_argument("--output-md", required=True, type=Path)
    parser.add_argument(
        "--expected-new-prefix",
        action="append",
        default=["ANNOVAR_dbscSNV_", "dbscSNV_"],
    )
    args = parser.parse_args()

    before_fields, before, before_duplicates = read_table(args.before)
    after_fields, after, after_duplicates = read_table(args.after)
    before_keys, after_keys = set(before), set(after)
    added_fields = sorted(set(after_fields) - set(before_fields))
    deleted_fields = sorted(set(before_fields) - set(after_fields))
    common_fields = [field for field in before_fields if field in after_fields]
    value_changes = {
        field: sum(before[key].get(field, "") != after[key].get(field, "") for key in before_keys & after_keys)
        for field in common_fields
    }
    non_expected_fields = {
        field: count for field, count in value_changes.items()
        if count and not any(field.startswith(prefix) for prefix in args.expected_new_prefix)
    }
    order_changed = [field for field in before_fields if field in after_fields] != [field for field in after_fields if field in before_fields]
    report = {
        "before": str(args.before),
        "after": str(args.after),
        "before_row_count": len(before),
        "after_row_count": len(after),
        "added_fields": added_fields,
        "deleted_fields": deleted_fields,
        "old_field_value_change_counts": value_changes,
        "non_expected_old_field_changes": non_expected_fields,
        "added_variant_keys": sorted(after_keys - before_keys),
        "lost_variant_keys": sorted(before_keys - after_keys),
        "duplicate_variant_keys_before": before_duplicates,
        "duplicate_variant_keys_after": after_duplicates,
        "order_changed": order_changed,
        "expected_new_field_prefixes": args.expected_new_prefix,
        "acceptance": {
            "added_key_zero": not (after_keys - before_keys),
            "lost_key_zero": not (before_keys - after_keys),
            "duplicate_key_zero": not (before_duplicates or after_duplicates),
            "unexpected_old_field_changes_zero": not non_expected_fields,
        },
    }
    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    args.output_json.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = [
        "# 注释数据库接入前后字段稳定性验收",
        "",
        f"- before行数：`{report['before_row_count']}`",
        f"- after行数：`{report['after_row_count']}`",
        f"- 新增字段：`{json.dumps(added_fields, ensure_ascii=False)}`",
        f"- 删除字段：`{json.dumps(deleted_fields, ensure_ascii=False)}`",
        f"- 新增variant_key：`{len(report['added_variant_keys'])}`",
        f"- 丢失variant_key：`{len(report['lost_variant_keys'])}`",
        f"- 顺序是否变化：`{order_changed}`（不影响按key查询结果）",
        f"- 非预期旧字段变化：`{json.dumps(non_expected_fields, ensure_ascii=False)}`",
        "",
        "## 验收标准",
        "",
    ]
    for key, value in report["acceptance"].items():
        lines.append(f"- {key}: `{value}`")
    args.output_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({
        "added_fields": added_fields,
        "deleted_fields": deleted_fields,
        "added_keys": len(report["added_variant_keys"]),
        "lost_keys": len(report["lost_variant_keys"]),
        "unexpected_old_field_changes": len(non_expected_fields),
        "order_changed": order_changed,
    }, ensure_ascii=False))
    return 0 if all(report["acceptance"].values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
