#!/usr/bin/env python3
"""Aggregate patient-level ClinPGx rows into Chinese oncology drug guidance groups."""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter, defaultdict
from pathlib import Path


DRUGS = {
    "fluorouracil": ("氟尿嘧啶", "氟嘧啶类抗代谢药", "胃癌、结直肠癌等消化道肿瘤"),
    "capecitabine": ("卡培他滨", "口服氟嘧啶类抗代谢药", "胃癌、结直肠癌、乳腺癌"),
    "cisplatin": ("顺铂", "铂类化疗药", "胃癌、肺癌及多种实体瘤"),
    "oxaliplatin": ("奥沙利铂", "铂类化疗药", "胃癌、结直肠癌"),
    "carboplatin": ("卡铂", "铂类化疗药", "肺癌、卵巢癌及多种实体瘤"),
    "platinum compounds": ("铂类化合物", "铂类化疗药", "多种实体瘤"),
    "paclitaxel": ("紫杉醇", "紫杉烷类化疗药", "胃癌、乳腺癌、卵巢癌、肺癌"),
    "docetaxel": ("多西他赛", "紫杉烷类化疗药", "胃癌、乳腺癌、肺癌、前列腺癌"),
    "gemcitabine": ("吉西他滨", "核苷类似物抗代谢药", "胰腺癌、胆道癌、肺癌、膀胱癌"),
    "irinotecan": ("伊立替康", "拓扑异构酶I抑制剂", "结直肠癌、胃癌"),
    "doxorubicin": ("多柔比星", "蒽环类化疗药", "乳腺癌、淋巴瘤、肉瘤等"),
    "cyclophosphamide": ("环磷酰胺", "烷化剂", "淋巴瘤、乳腺癌等"),
    "methotrexate": ("甲氨蝶呤", "抗叶酸代谢药", "白血病、淋巴瘤、骨肉瘤等"),
}
LEVEL_RANK = {"1A": 0, "1B": 1, "2A": 2, "2B": 3, "3": 4, "4": 5}
DIRECTION_RE = re.compile(r"(增加|降低)\((\d+)条\)")


def read_tsv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def write_tsv(path: Path, rows: list[dict[str, object]]) -> None:
    fields = list(rows[0]) if rows else []
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t")
        writer.writeheader()
        writer.writerows(rows)


def rank(value: str) -> int:
    return min((LEVEL_RANK.get(item, 9) for item in value.split("|")), default=9)


def directional_counts(value: str) -> Counter[str]:
    counts: Counter[str] = Counter()
    for direction, count in DIRECTION_RE.findall(value or ""):
        counts[direction] += int(count)
    return counts


def direction_label(counts: Counter[str]) -> str:
    increase, decrease = counts["增加"], counts["降低"]
    if increase and decrease:
        return "无明确结论"
    if increase:
        return "增加"
    if decrease:
        return "降低"
    return "无明确影响"


def summarize_drug(drug: str, rows: list[dict[str, str]]) -> dict[str, object]:
    name_zh, drug_class, indications = DRUGS[drug]
    efficacy: Counter[str] = Counter()
    toxicity: Counter[str] = Counter()
    high_efficacy: Counter[str] = Counter()
    high_toxicity: Counter[str] = Counter()
    for row in rows:
        eff = directional_counts(row.get("efficacy_effect", ""))
        tox = directional_counts(row.get("toxicity_effect", ""))
        efficacy.update(eff)
        toxicity.update(tox)
        if rank(row.get("evidence_level", "")) <= LEVEL_RANK["2B"]:
            high_efficacy.update(eff)
            high_toxicity.update(tox)

    high_conflict = (
        bool(high_efficacy["增加"] and high_efficacy["降低"])
        or bool(high_toxicity["增加"] and high_toxicity["降低"])
    )
    if high_conflict:
        group = "按常规方案评估"
        recommendation = "现有证据方向不一致，暂不支持依据药物基因组结果调整方案，按常规临床方案评估"
    elif high_toxicity["增加"]:
        group = "谨慎使用"
        recommendation = "谨慎使用；存在较高等级毒性增加提示，建议加强监测或评估替代方案"
    elif high_efficacy["降低"]:
        group = "谨慎使用"
        recommendation = "谨慎使用；存在较高等级疗效降低提示，建议评估替代方案"
    elif high_efficacy["增加"]:
        group = "可优先考虑"
        recommendation = "可优先考虑；仍需结合肿瘤类型、分期、指南和患者状况"
    else:
        group = "按常规方案评估"
        recommendation = "当前药物基因组证据不足以支持调整，按常规临床方案评估"
        if toxicity["增加"] or efficacy["降低"]:
            recommendation += "；同时关注低等级研究提示"

    levels = sorted(
        {item for row in rows for item in row.get("evidence_level", "").split("|") if item},
        key=lambda item: LEVEL_RANK.get(item, 9),
    )
    return {
        "drug": drug,
        "drug_name_zh": name_zh,
        "drug_class_zh": drug_class,
        "common_oncology_indications_zh": indications,
        "genes": "|".join(sorted({row.get("gene", ".") for row in rows})),
        "variant_count": len({row.get("variant_key", ".") for row in rows}),
        "best_evidence_level": levels[0] if levels else ".",
        "all_evidence_levels": "|".join(levels) or ".",
        "efficacy_direction_zh": direction_label(high_efficacy),
        "toxicity_direction_zh": direction_label(high_toxicity),
        "recommendation_group_zh": group,
        "recommendation_zh": recommendation,
        "high_level_conflict": "yes" if high_conflict else "no",
        "source": "ClinPGx患者基因型匹配证据汇总",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--patient-summary", required=True, type=Path)
    parser.add_argument("--output-prefix", required=True, type=Path)
    parser.add_argument("--sample", required=True)
    args = parser.parse_args()

    by_drug: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in read_tsv(args.patient_summary):
        drug = row.get("drug", "").lower()
        try:
            matched = int(row.get("patient_genotype_matched_count", "0") or 0)
        except ValueError:
            matched = 0
        if drug in DRUGS and matched > 0:
            by_drug[drug].append(row)

    summaries = [summarize_drug(drug, by_drug[drug]) for drug in DRUGS if by_drug.get(drug)]
    for row in summaries:
        row["sample"] = args.sample
    summaries.sort(key=lambda row: (
        {"可优先考虑": 0, "谨慎使用": 1, "按常规方案评估": 2}.get(
            str(row["recommendation_group_zh"]), 9
        ),
        str(row["drug_name_zh"]),
    ))
    table = args.output_prefix.with_suffix(".clinpgx_oncology_drug_summary_zh.tsv")
    write_tsv(table, summaries)
    counts = Counter(str(row["recommendation_group_zh"]) for row in summaries)
    payload = {
        "sample": args.sample,
        "oncology_drug_count": len(summaries),
        "recommendation_group_counts": dict(counts),
        "table": str(table),
        "warning": "本表为药物基因组学辅助分层，不构成独立处方建议。",
    }
    summary = args.output_prefix.with_suffix(".clinpgx_oncology_drug_summary_zh.json")
    summary.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
