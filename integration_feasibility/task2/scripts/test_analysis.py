import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from collect_results import validate_sources
from compare_results import ARCHIVE, differences


class AnalysisTests(unittest.TestCase):
    def test_portable_and_legacy_calculator(self):
        key = "engine/pipeline/metrics/calculator.py"
        digest = hashlib.sha256(b"source\r\n").hexdigest()
        with tempfile.TemporaryDirectory(prefix="fixture tree ") as tmp:
            root = Path(tmp)
            path = root / key
            path.parent.mkdir(parents=True)
            for name in ("majordomo/" + key, ("old/majordomo/" + key).replace("/", "\\")):
                provenance = {"source_sha256": {name: digest}}
                for raw in (b"source\n", b"source\r\n"):
                    path.write_bytes(raw)
                    self.assertEqual(validate_sources(root, provenance)["majordomo/" + key],
                                     hashlib.sha256(raw).hexdigest())
                path.write_bytes(b"changed")
                with self.assertRaises(ValueError):
                    validate_sources(root, provenance)

    def test_semantic_differences(self):
        expected = json.loads((ARCHIVE / "invalid.majordomo.json").read_text())
        actual = copy.deepcopy(expected)
        actual["generated_at_utc"] = "another run"
        actual["build_errors"][0] = actual["build_errors"][0].replace("\r\n", "\n")
        self.assertEqual(differences(actual, expected), [])
        actual["rules"].popitem()
        actual["metrics"]["code_lines"] += 1
        actual["student_display"] = {"topic_results": {}, "pdps_results": [], "out_of_scope_results": []}
        actual["build_errors"] = []
        self.assertEqual(set(differences(actual, expected)),
                         {"rules", "metrics", "coverage", "visible_rules", "build_errors"})
