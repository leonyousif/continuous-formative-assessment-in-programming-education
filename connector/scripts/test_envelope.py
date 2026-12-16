"""Exercise the delivery serializer using public synthetic records only."""
import hashlib
import json
import unittest

from connector import PLUGIN, TASK2, envelope


class EnvelopeTests(unittest.TestCase):
    def test_archived_bindings(self):
        manifest = TASK2 / "evidence/evolved-manifest.json"
        bindings = json.loads(manifest.read_text(encoding="utf-8"))["bindings"]
        self.assertEqual(set(bindings), {"a1_main", "a2_main", "b1_main", "a1_other", "invalid_other"})
        ids = set()
        for key, binding in bindings.items():
            with self.subTest(binding=key):
                body = json.loads(envelope(key, manifest))
                self.assertEqual(body["identity"], binding["identity"])
                self.assertEqual(body["content_hash"], body["result"]["content_hash"])
                self.assertEqual(body["state"], "error" if key == "invalid_other" else "available")
                result_id = body.pop("result_id")
                canonical = json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
                self.assertEqual(result_id, hashlib.sha256(canonical).hexdigest())
                ids.add(result_id)
        self.assertEqual(len(ids), 5)

    def test_native_plugin_source(self):
        self.assertIn("local_revisioningest", (PLUGIN / "version.php").read_text(encoding="utf-8"))
