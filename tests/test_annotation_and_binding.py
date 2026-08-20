#!/usr/bin/env python3

import csv
import importlib.util
import json
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


BINDING = load_module("hla_binding_predict", ROOT / "scripts/hla_binding_predict.py")
MERGE = load_module("merge_variant_annotations", ROOT / "scripts/merge_variant_annotations.py")
KNOWLEDGE = load_module(
    "enrich_annotation_knowledge",
    ROOT / "scripts/enrich_annotation_knowledge.py",
)
DELIVERY = load_module("build_web_delivery", ROOT / "scripts/build_web_delivery.py")
EDUCATIONAL = load_module(
    "educational_traits_from_vcf",
    ROOT / "scripts/educational_traits_from_vcf.py",
)
GERMLINE = load_module("germline_interpret", ROOT / "scripts/germline_interpret.py")


class BindingParserTest(unittest.TestCase):
    def test_netmhcpan_parser_and_consensus(self):
        records = [("pep1", "NLVPMVATV")]
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            raw = tmp / "net.raw.txt"
            raw.write_text(
                " Pos MHC Peptide Core Of Gp Gl Ip Il Icore Identity "
                "Score_EL %Rank_EL Score_BA %Rank_BA Aff(nM) BindLevel\n"
                " 1 HLA-A02:01 NLVPMVATV NLVPMVATV 0 0 0 0 0 NLVPMVATV "
                "pep1 0.9 0.2 0.8 0.3 25.0 <= SB\n"
            )
            parsed = BINDING.parse_netmhcpan(raw, records)
            key = ("pep1", "NLVPMVATV", "HLA-A*02:01")
            self.assertEqual(parsed[key]["affinity_nm"], "25.0")
            self.assertEqual(parsed[key]["rank_el"], "0.2")
            self.assertEqual(parsed[key]["native_bind_level"], "SB")

            flurry = {
                key: {
                    "affinity_nm": "40",
                    "affinity_percentile": "0.4",
                    "presentation_score": "0.8",
                    "presentation_percentile": "0.3",
                }
            }
            output = tmp / "consensus.tsv"
            BINDING.write_consensus(
                records, ["HLA-A*02:01"], parsed, flurry, {}, output,
                strong_nm=50, weak_nm=500,
                netmhcpan_strong_rank=0.5, netmhcpan_weak_rank=2.0,
            )
            with output.open() as handle:
                row = next(csv.DictReader(handle, delimiter="\t"))
            self.assertEqual(row["consensus_class"], "both_strong")
            self.assertEqual(row["strong_binder_tools"], "NetMHCpan,MHCflurry")


class AnnotationMergeTest(unittest.TestCase):
    def test_vep_annovar_merge(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            vep = tmp / "vep.vcf"
            vep.write_text(
                "##fileformat=VCFv4.2\n"
                '##INFO=<ID=CSQ,Number=.,Type=String,Description="VEP. Format: '
                'Allele|Consequence|IMPACT|SYMBOL|Gene|Feature|HGVSc|HGVSp|CANONICAL|MAX_AF">\n'
                "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tTUMOR\tNORMAL\n"
                "chr17\t7674220\t.\tC\tT\t.\tPASS\tTLOD=12.4;"
                "CSQ=T|missense_variant|MODERATE|TP53|ENSG1|ENST1|ENST1:c.1C>T|"
                "ENSP1:p.P1L|YES|0.0001\tGT:AD:AF:DP\t0/1:90,10:0.1:100\t0/0:100,0:0:100\n"
            )
            annovar = tmp / "multianno.txt"
            annovar.write_text(
                "Chr\tStart\tEnd\tRef\tAlt\tFunc.refGene\tGene.refGene\tavsnp151\n"
                "17\t7674220\t7674220\tC\tT\texonic\tTP53\trs123\n"
            )
            _, vep_rows = MERGE.parse_vep_vcf(vep, "TUMOR", "NORMAL")
            _, annovar_rows = MERGE.parse_annovar(annovar)
            key = "GRCh38:17:7674220:C:T"
            self.assertEqual(vep_rows[key]["VCF_TUMOR_ALT_reads"], "10")
            self.assertEqual(vep_rows[key]["VEP_SYMBOL"], "TP53")
            self.assertEqual(annovar_rows[key]["ANNOVAR_avsnp151"], "rs123")

    def test_vcf_and_annovar_indel_keys_are_equivalent(self):
        self.assertEqual(
            MERGE.variant_key("chr1", "100", "AT", "A"),
            MERGE.annovar_variant_key("1", "101", "T", "-"),
        )
        self.assertEqual(
            MERGE.variant_key("chr1", "100", "A", "AT"),
            MERGE.annovar_variant_key("1", "100", "-", "T"),
        )
        self.assertEqual(
            DELIVERY.variant_key("chr1", 100, "AT", "A"),
            "GRCh38:1:101:T:-",
        )

    def test_annovar_spanning_deletion_key_matches_vcf_star_allele(self):
        self.assertEqual(
            MERGE.annovar_variant_key("chr12", "110436697", "T", "0"),
            MERGE.variant_key("chr12", "110436697", "T", "*"),
        )


class KnowledgeAnnotationTest(unittest.TestCase):
    def test_exact_and_gene_context_matches_are_separated(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            civic = tmp / "civic.vcf"
            civic.write_text(
                "##fileformat=VCFv4.2\n"
                '##INFO=<ID=CSQ,Number=.,Type=String,Description="Format: '
                'Allele|SYMBOL|CIViC Variant Name|CIViC Entity Significance|'
                'CIViC Entity Disease|CIViC Entity Therapies|CIViC Evidence Level|'
                'CIViC Variant URL">\n'
                "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n"
                "17\t1\t.\tC\tT\t.\t.\tCSQ=T|TP53|R248Q|SENSITIVITY|Cancer|DrugA|A|"
                "https://civic.example/1\n"
            )
            dgidb = tmp / "interactions.tsv"
            dgidb.write_text(
                "gene_name\tdrug_name\tdrug_is_approved\tdrug_is_antineoplastic\t"
                "interaction_source_db_name\tinteraction_types\tevidence_score\n"
                "TP53\tDrugB\ttrue\ttrue\tSourceDB\tinhibitor\t2\n"
            )
            clinpgx = tmp / "clinicalVariants.zip"
            with zipfile.ZipFile(clinpgx, "w") as archive:
                archive.writestr(
                    "clinicalVariants.tsv",
                    "variant\tgene\ttype\tlevel of evidence\tchemicals\tphenotypes\n"
                    "rs123\tTP53\tToxicity\t1A\tDrugC\tCancer\n",
                )
            mim = tmp / "mim2gene.txt"
            mim.write_text("191170\tgene\t7157\tTP53\tENSG00000141510\n")

            civic_rows = KNOWLEDGE.load_civic(civic, {"TP53"})
            dgidb_rows = KNOWLEDGE.load_dgidb(dgidb, {"TP53"})
            clinpgx_rows = KNOWLEDGE.load_clinpgx(clinpgx, {"rs123"})
            mim_rows = KNOWLEDGE.load_mim2gene(mim, {"TP53"})

            self.assertEqual(
                KNOWLEDGE.civic_columns(["TP53"], civic_rows)["KNOWLEDGE_CIVIC_MATCH_TYPE"],
                "gene_context_only",
            )
            self.assertEqual(
                KNOWLEDGE.dgidb_columns(["TP53"], dgidb_rows, 10)["KNOWLEDGE_DGIDB_MATCH_TYPE"],
                "gene_context_only",
            )
            self.assertEqual(
                KNOWLEDGE.clinpgx_columns({"rs123"}, clinpgx_rows)["KNOWLEDGE_CLINPGX_MATCH_TYPE"],
                "exact_rsid",
            )
            self.assertEqual(
                KNOWLEDGE.mim2gene_columns(["TP53"], mim_rows)["KNOWLEDGE_OMIM_GENE_IDS"],
                "191170",
            )

    def test_delivery_keeps_database_sources_and_annotations(self):
        compact = DELIVERY.compact_annotations({
            "EXTERNAL_CLINVAR_CLNSIG": "Pathogenic",
            "EXTERNAL_GNOMAD_AF": "0.0001",
            "ANNOVAR_avsnp151": "rs123",
            "KNOWLEDGE_DGIDB_DRUGS": "DrugB",
            "KNOWLEDGE_DGIDB_MATCH_TYPE": "gene_context_only",
            "ONCOKB_ONCOGENIC": "Oncogenic",
            "ONCOKB_TUMOR_CONTEXT_MODE": "unknown",
            "ONCOKB_THERAPEUTIC_REPORTING_ALLOWED": "false",
        })
        self.assertEqual(compact["ClinVar"], "Pathogenic")
        self.assertEqual(compact["gnomAD_AF"], "0.0001")
        self.assertEqual(compact["DGIdb_context"], "DrugB")
        self.assertEqual(
            compact["KNOWLEDGE_DGIDB_MATCH_TYPE"],
            "gene_context_only",
        )
        self.assertEqual(compact["OncoKB_oncogenic"], "Oncogenic")
        self.assertEqual(compact["OncoKB_tumor_context_mode"], "unknown")
        self.assertEqual(compact["OncoKB_therapy_reporting_allowed"], "false")


class GermlineInterpretationTest(unittest.TestCase):
    def test_common_pathogenic_label_is_not_a_monogenic_candidate(self):
        self.assertFalse(
            GERMLINE.population_frequency_allows_monogenic_candidate(
                {"max_population_af": "0.236"}, 0.01
            )
        )
        self.assertTrue(
            GERMLINE.population_frequency_allows_monogenic_candidate(
                {"max_population_af": "0.0002"}, 0.01
            )
        )
        self.assertTrue(
            GERMLINE.population_frequency_allows_monogenic_candidate(
                {"max_population_af": "."}, 0.01
            )
        )

    def test_report_separates_secondary_findings_carriers_and_traits(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp)
            subprocess.run(
                [
                    "python3", str(ROOT / "scripts/germline_interpret.py"),
                    "--annotations",
                    str(ROOT / "testdata/germline/demo.annotations_wide.tsv"),
                    "--output-dir", str(output),
                    "--sample", "DEMO",
                    "--acmg-genes",
                    str(ROOT / "resources/germline/acmg_sf_v3.3_genes.tsv"),
                    "--acmg-biallelic-genes",
                    str(ROOT / "resources/germline/acmg_sf_v3.3_biallelic_genes.txt"),
                    "--traits",
                    str(ROOT / "resources/germline/educational_traits.tsv"),
                    "--gene-disease",
                    str(ROOT / "resources/germline/gene_disease.example.tsv"),
                    "--report-vus",
                ],
                check=True,
                capture_output=True,
                text=True,
            )
            summary = json.loads(
                (output / "DEMO.germline_summary.json").read_text()
            )
            self.assertEqual(summary["pathogenic_candidates"], 2)
            self.assertEqual(summary["acmg_sf_candidates"], 1)
            self.assertEqual(summary["carrier_candidates"], 1)
            self.assertEqual(summary["educational_trait_matches"], 2)

            with (output / "DEMO.acmg_sf_candidates.tsv").open() as handle:
                acmg = list(csv.DictReader(handle, delimiter="\t"))
            self.assertEqual([row["gene"] for row in acmg], ["BRCA1"])

            with (output / "DEMO.carrier_candidates.tsv").open() as handle:
                carriers = list(csv.DictReader(handle, delimiter="\t"))
            self.assertEqual([row["gene"] for row in carriers], ["ATP7B"])

            report = (output / "DEMO.germline_report.md").read_text()
            self.assertIn("未经临床审核", report)
            self.assertIn("未取得次要发现同意", report)
            self.assertIn("酒精代谢相关特征", report)


class EducationalTraitsTest(unittest.TestCase):
    def test_active_genotype_scoring_preserves_no_call_and_withholds_sparse_pgs(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp)
            vcf = output / "panel.vcf"
            vcf.write_text(
                "##fileformat=VCFv4.2\n"
                "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tDEMO\n"
                "chr12\t111803962\trs671\tG\tA\t.\tPASS\t.\tGT:DP:GQ:AD\t0/1:60:99:30,30\n"
                "chr4\t99318162\trs1229984\tT\tC\t.\tPASS\t.\tGT:DP:GQ:AD\t0/0:45:80:45,0\n"
                "chr1\t156348350\trs12132919\tC\tA\t.\tPASS\t.\tGT:DP:GQ:AD\t0/1:40:70:20,20\n",
                encoding="utf-8",
            )
            subprocess.run(
                [
                    "python3", str(ROOT / "scripts/educational_traits_from_vcf.py"),
                    "score",
                    "--vcf", str(vcf),
                    "--direct-traits",
                    str(ROOT / "resources/germline/educational_traits.tsv"),
                    "--pgs-loci",
                    str(ROOT / "resources/germline/educational_pgs_loci_v1.tsv"),
                    "--pgs-scores",
                    str(ROOT / "resources/germline/educational_pgs_scores_v1.tsv"),
                    "--output-dir", str(output),
                    "--sample", "DEMO",
                ],
                check=True,
                capture_output=True,
                text=True,
            )
            summary = json.loads(
                (output / "DEMO.educational_summary.json").read_text(encoding="utf-8")
            )
            # 138 panel records collapse to 137 unique GRCh38 positions because
            # rs1229984 is used by both the direct trait and one PGS score.
            self.assertEqual(summary["panel"]["unique_target_positions"], 137)
            self.assertEqual(summary["panel"]["callable_unique_positions"], 3)
            self.assertEqual(summary["direct_traits"][0]["effect_allele_dosage"], 1)
            self.assertEqual(summary["direct_traits"][1]["effect_allele_dosage"], 2)
            score = next(
                item for item in summary["pgs_scores"]
                if item["score_id"] == "PGS000129"
            )
            self.assertEqual(score["interpretation_status"], "withheld_low_coverage")
            self.assertLess(score["call_rate"], 0.8)
            self.assertEqual(score["raw_score"], "")


if __name__ == "__main__":
    unittest.main()
