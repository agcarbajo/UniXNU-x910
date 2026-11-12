"""Run in WSL: verify the PM setting is restored on success, failure and TERM."""
from pathlib import Path
import subprocess
import tempfile
import unittest

SOURCE = Path(__file__).resolve().parents[1]/'firmware/ubuntu-panel-serialized.sh'


class PanelPMRestore(unittest.TestCase):
    def test_restoration(self):
        for previous in ('0', '1'):
            for outcome, expected in (('exit 0', 0), ('exit 7', 7),
                                      ('kill -TERM "$PPID"; exit 0', 143)):
                with self.subTest(previous=previous, outcome=outcome):
                    with tempfile.TemporaryDirectory() as directory:
                        root = Path(directory)
                        control = root/'pm_async'
                        control.write_text(previous+'\n')
                        helper = root/'panel-helper'
                        helper.write_text('#!/bin/sh\n'
                                          f'[ "$(cat {control})" = 0 ] || exit 99\n'
                                          + outcome+'\n')
                        helper.chmod(0o755)
                        source = SOURCE.read_text().replace('/sys/power/pm_async', str(control))
                        source = source.replace('/usr/libexec/ubuntu-gts9u-panel-coldboot-recover', str(helper))
                        result = subprocess.run(['sh', '-s'], input=source, text=True,
                                                capture_output=True, timeout=10)
                        self.assertEqual(result.returncode, expected, result.stderr)
                        self.assertEqual(control.read_text(), previous+'\n')


if __name__ == '__main__':
    unittest.main()
