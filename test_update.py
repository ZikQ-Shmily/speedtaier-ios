"""Local regression tests. No external requests or real credentials needed."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import URLError

import update_serverlist as catalog


class CatalogTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.output = Path(temp.name) / "serverlist_decrypted.json"
        self.old = catalog.OUTPUT.read_bytes()
        self.output.write_bytes(self.old)
        self.rows = json.loads(self.old)

    def rejected(self, rows):
        with self.assertRaises(ValueError):
            catalog.update(rows, self.output)
        self.assertEqual(self.output.read_bytes(), self.old)

    def test_order_does_not_create_a_commit(self):
        result = catalog.update(self.rows[::-1], self.output)
        self.assertIn("未变化", result)
        self.assertEqual(self.output.read_bytes(), self.old)

    def test_changes_publish_once(self):
        rows = copy.deepcopy(self.rows)
        rows[0]["port"] = "62009" if rows[0]["port"] != "62009" else "62008"
        rows.pop()
        self.assertIn("移除 1", catalog.update(rows, self.output))
        self.assertEqual(json.loads(self.output.read_bytes()), rows)
        self.assertIn("未变化", catalog.update(rows, self.output))

    def test_large_address_change_is_held(self):
        rows = copy.deepcopy(self.rows)
        for i, node in enumerate(rows):
            node["ip"] = self.rows[i - 1]["ip"]
        self.rejected(rows)

    def test_incomplete_or_duplicate(self):
        self.rejected([])
        self.rejected(self.rows[:3])
        self.rejected(self.rows + [self.rows[-1]])

    def test_malformed_nodes(self):
        for key, value in (("ip", "127.0.0.1"), ("ip", "192.168.0.1"),
                           ("ip", "225.1.1.1"), ("port", "0"), ("port", "65536"),
                           ("name", ""), ("p", None)):
            self.rejected([{**self.rows[0], key: value}] + self.rows[1:])

    def test_invalid_download(self):
        for bad in (b"", b"0f", b"<!DOCTYPE html>"):
            with self.assertRaises(ValueError):
                catalog.parse_catalog(bad)

    def test_network_failure(self):
        with patch("urllib.request.urlopen", side_effect=URLError("offline")) as request, \
             patch("time.sleep"):
            with self.assertRaises(URLError):
                catalog.download()
        self.assertEqual(request.call_count, 3)

    def test_failed_replace_preserves_last_version(self):
        with patch("os.replace", side_effect=OSError("disk unavailable")):
            with self.assertRaises(OSError):
                catalog.update(self.rows[:-1], self.output)
        self.assertEqual(self.output.read_bytes(), self.old)


if __name__ == "__main__":
    unittest.main()
