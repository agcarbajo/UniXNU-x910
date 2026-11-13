import json
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from x910_fairplay_iokit_source_audit import build_report, inspect, scan_root

class AuditTests(unittest.TestCase):
    def test_bounded_detection_and_redaction(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            allowed = root / "source" / "iokit" / "Kernel"
            allowed.mkdir(parents=True)
            (allowed / "IOUserClient.cpp").write_text("is_io_service_open_extended() mac_iokit_check_open_service() SECRET_DO_NOT_EXPORT")
            (root / "IOUserClient.cpp").write_text("is_io_connect_method")
            result = scan_root(root)
            self.assertEqual(len(result["source_candidates"]), 1)
            self.assertTrue(result["source_candidates"][0]["symbols"]["open_extended_entry"])
            self.assertFalse(result["source_candidates"][0]["symbols"]["connect_method_entry"])
            self.assertNotIn("SECRET", json.dumps(result))
            self.assertNotIn(str(root), json.dumps(result))

    def test_symlinks_and_large_files_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            folder=root/"iokit"/"Kernel"
            folder.mkdir(parents=True)
            original=root/"original"
            original.write_text("is_io_service_open_extended")
            link=folder/"IOUserClient.cpp"
            link.symlink_to(original)
            self.assertIsNone(inspect(link))
            link.unlink()
            link.write_bytes(b"x"*(2*1024*1024+1))
            self.assertIsNone(inspect(link))

    def test_report_is_noninvasive(self):
        with tempfile.TemporaryDirectory() as tmp:
            report=build_report({"fixture":Path(tmp)})
            self.assertEqual(report["status"],"SOURCE_NOT_LOCATED")
            self.assertFalse(report["hook_verified"])
            self.assertFalse(report["tablet_contacted"])
            self.assertFalse(report["raw_source_or_paths_exported"])

if __name__=="__main__":
    unittest.main()
