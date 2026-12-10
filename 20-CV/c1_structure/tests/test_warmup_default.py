"""启动预热默认开启；C1_STRUCTURE_WARMUP=0 可显式关闭。"""
import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # <repo>/20-CV
CODE = 'from c1_structure import config; print(config.WARMUP_ON_START)'


def _warmup_value(value):
    env = os.environ.copy()
    env.pop('C1_STRUCTURE_WARMUP', None)
    if value is not None:
        env['C1_STRUCTURE_WARMUP'] = value
    out = subprocess.run(
        [sys.executable, '-c', CODE], cwd=str(ROOT), env=env,
        capture_output=True, text=True, check=True)
    return out.stdout.strip()


class WarmupDefaultTests(unittest.TestCase):
    def test_default_is_on(self):
        self.assertEqual('True', _warmup_value(None))

    def test_explicit_zero_disables(self):
        self.assertEqual('False', _warmup_value('0'))

    def test_explicit_one_enables(self):
        self.assertEqual('True', _warmup_value('1'))


if __name__ == '__main__':
    unittest.main()
