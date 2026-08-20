#!/usr/bin/env python3

import importlib.util
import io
import json
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("oncokb_annotate", ROOT / "scripts/oncokb_annotate.py")
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader
SPEC.loader.exec_module(MODULE)


class Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


class OncoKbContextTest(unittest.TestCase):
    def test_unknown_context_omits_tumor_type(self):
        with tempfile.TemporaryDirectory() as tmp:
            args = Namespace(
                oncotree_code="", base_url="https://www.oncokb.org", raw_dir=Path(tmp),
                refresh=True, ca_bundle=None, timeout=10, delay=0,
            )
            payload = {"geneExist": True, "variantExist": True, "alleleExist": True}
            captured = {}

            def fake_urlopen(request, **kwargs):
                captured["url"] = request.full_url
                return Response(json.dumps(payload).encode())

            with patch.object(MODULE.urllib.request, "urlopen", fake_urlopen):
                result, status, _ = MODULE.request_json(
                    args, "secret", {
                        "VEP_SYMBOL": "BRAF", "VEP_HGVSp": "p.Val600Glu",
                        "VEP_Consequence": "missense_variant",
                    }
                )
            self.assertEqual(status, "queried")
            self.assertTrue(result["alleleExist"])
            self.assertNotIn("tumorType", captured["url"])

    def test_unknown_context_never_allows_therapy_reporting(self):
        allowed, status, caveat = MODULE.therapeutic_policy("unknown")
        self.assertFalse(allowed)
        self.assertEqual(status, "unknown_context_not_reportable")
        self.assertIn("no_patient_specific_therapy_claim", caveat)

    def test_specific_context_allows_tumor_specific_reporting(self):
        allowed, status, caveat = MODULE.therapeutic_policy("specific")
        self.assertTrue(allowed)
        self.assertEqual(status, "tumor_specific_reportable")
        self.assertEqual(caveat, ".")


if __name__ == "__main__":
    unittest.main()

