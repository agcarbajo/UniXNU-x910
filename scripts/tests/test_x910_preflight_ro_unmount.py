#!/usr/bin/env python3
"""Static regression test for safe TWRP ESP read-only mount cleanup."""
from pathlib import Path
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

SOURCE=Path(__file__).resolve().parents[1]/"x910_services_preflight.py"
sys.path.insert(0, str(SOURCE.parent))
from x910_services_preflight import capture_photo, recovery_details


class PreflightPhotoTests(unittest.TestCase):
    @patch("x910_services_preflight.time.sleep")
    @patch("x910_services_preflight.cmd")
    def test_retries_degenerate_obs_frame_before_publishing(self, cmd, _sleep):
        frames = iter([(1, 38), (1280, 800)])

        def fake_capture(args, **_kwargs):
            width, height = next(frames)
            header = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
            Path(args[-1]).write_bytes(header + struct.pack(">II", width, height))
            return subprocess.CompletedProcess(args, 0)

        cmd.side_effect = fake_capture
        with TemporaryDirectory() as directory:
            camera = Path(directory)
            python = camera / ".venv/bin/python"
            python.parent.mkdir(parents=True)
            python.touch()
            (camera / "obs_shot.py").touch()
            destination = camera / "camera.png"

            self.assertTrue(capture_photo(destination, camera))
            self.assertEqual(cmd.call_count, 2)
            self.assertEqual(struct.unpack(">II", destination.read_bytes()[16:24]), (1280, 800))
            self.assertFalse(destination.with_suffix(".pending.png").exists())

class PreflightUnmountTests(unittest.TestCase):
    def test_leave_cwd_then_unmount_after_hashing(self):
        source=SOURCE.read_text()
        begin=source.index("P=/tmp/x910-github-preflight")
        end=source.index('"""',begin)
        block=source[begin:end]
        self.assertIn('if grep -q " $P " /proc/mounts',block)
        self.assertIn("trap 'cd /; umount",block)
        self.assertIn('cd "$P"',block)
        cleanup="cd /"+chr(10)+'umount "$P"'+chr(10)+"trap - EXIT"
        self.assertIn(cleanup,block)
        self.assertGreater(block.index(cleanup),block.index('sha256sum "$p"'))
        self.assertNotIn('mount -t vfat /dev/block/sda36',block)

    @patch("x910_services_preflight.cmd")
    def test_wrong_recovery_model_stops_before_partition_access(self, cmd):
        cmd.side_effect = [
            subprocess.CompletedProcess([], 0, b"List of devices attached\nexample\trecovery\n"),
            subprocess.CompletedProcess([], 0, b"SM-X710\n"),
        ]

        report = recovery_details("adb")

        self.assertEqual(report["state"], "unexpected_recovery_device")
        self.assertNotIn("esp_probe", report)
        self.assertNotIn("example", repr(report))
        self.assertEqual(cmd.call_count, 2)
        self.assertEqual(cmd.call_args.args[0],
                         ["adb", "-s", "example", "shell", "getprop ro.boot.em.model"])

    @patch("x910_services_preflight.cmd")
    def test_esp_script_is_sent_intact_to_bound_recovery(self, cmd):
        cmd.side_effect = [
            subprocess.CompletedProcess([], 0, output)
            for output in (b"List of devices attached\nexample\trecovery\n", b"SM-X910\n",
                           b"3.7.1_12-0\n", b"gts9u\n", b"45\n", b"536870912\n",
                           b"136901033984\n", b"")
        ]

        recovery_details("adb")

        self.assertEqual(cmd.call_args.args[0], ["adb", "-s", "example", "shell", "-T", "sh", "-s"])
        script = cmd.call_args.kwargs["input"].decode()
        self.assertTrue(script.startswith('set -eu\ntest "$(getprop ro.boot.em.model)" = SM-X910\n'))
        self.assertIn('test "$(readlink -f /dev/block/by-name/unixnuesp)" = /dev/block/sda36', script)
        self.assertTrue(script.endswith('umount "$P"\ntrap - EXIT\n'))

if __name__=="__main__":
    unittest.main()
