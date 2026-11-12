#!/usr/bin/env python3
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from x910_oslog_uuidtext_offline import (
    approved_archive, reuse_verified_metadata, verify_metadata)


class ReuseOnlyApprovedTests(unittest.TestCase):
    def create_archive(self, root, name, *, approved=True):
        path = root / name
        path.mkdir()
        state = {
            "boot_attempted": True,
            "recovery_verified": approved,
            "status": "selective_copy_complete",
            "preflight": {
                "ok": approved,
                "approved": approved,
                "local_hashes_match": approved,
                "esp_hashes_match": approved,
            },
        }
        (path / "inventory.json").write_text(json.dumps(state))
        return path

    def test_safe_reuse_of_verified_real_dsc_and_uuidtext(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            src = self.create_archive(root, "observe-20261112T180000Z")
            dst = self.create_archive(root, "observe-20261112T190000Z")
            manifest = []
            for folder, name, value in [
                ("dsc", "A"*32, b"hcsd" + b"X"*600),
                ("45", "B"*30, b"UUIDTEXT" + b"Y"*50),
            ]:
                file = src / "uuidtext" / folder / name
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_bytes(value)
                manifest.append({
                    "folder": folder, "file": name,
                    "bytes": len(value),
                    "sha256": hashlib.sha256(value).hexdigest()
                })
            (src / "dsc-inventory.json").write_text(
                json.dumps({"schema": 1, "copies": manifest}))
            self.assertTrue(approved_archive(src))
            self.assertTrue(approved_archive(dst))
            self.assertEqual(reuse_verified_metadata(dst), 2)
            verified, fp = verify_metadata(dst)
            self.assertEqual(len(verified), 2)
            self.assertEqual(len(fp), 64)
            self.assertEqual(
                (src/"uuidtext/dsc"/("A"*32)).stat().st_ino,
                (dst/"uuidtext/dsc"/("A"*32)).stat().st_ino)
            self.assertEqual(reuse_verified_metadata(dst), 0)

    def test_reject_unapproved_source(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            src = self.create_archive(root, "observe-20261112T180000Z", approved=False)
            dst = self.create_archive(root, "observe-20261112T190000Z")
            self.assertFalse(approved_archive(src))
            self.assertEqual(reuse_verified_metadata(dst), 0)

    def test_reject_unapproved_target(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            src = self.create_archive(root, "observe-20261112T180000Z")
            dst = self.create_archive(root, "observe-20261112T190000Z", approved=False)
            self.assertFalse(approved_archive(dst))
            self.assertEqual(reuse_verified_metadata(dst), 0)


if __name__ == "__main__":
    unittest.main()
