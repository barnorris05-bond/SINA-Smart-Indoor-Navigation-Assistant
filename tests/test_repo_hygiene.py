"""
tests/test_repo_hygiene.py

Guards for the Sprint A housekeeping: dead stubs stay gone, legacy
hardware helpers live in camera/legacy, no test scripts at the repo
root, and no syntax that breaks Python 3.10/3.11 (PEP 701 nested
same-quote f-strings).
"""

import os
import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SKIP_DIRS = {".git", "__pycache__", ".venv", "build", "dist",
             ".runtime", "node_modules", "release", "site-packages",
             ".pytest_cache", ".mypy_cache", ".tox", ".nox", "htmlcov"}

# f"...{ ... " ... }"  /  f'...{ ... ' ... }'  : a quote of the SAME kind
# opened inside the replacement field (valid only on Python >= 3.12).
NESTED_FSTRING = re.compile(r'''f"[^"\n]*\{[^{}\n"]*"|f'[^'\n]*\{[^{}\n']*\'''')


def py_files():
    """Yield repository .py files, pruning anything that is not our source.

    Directory pruning matters: a virtualenv created inside the tree under any
    name (`.ci313`, `.venv310`, `venv`, ...) contains third-party sources whose
    f-strings are none of this repository's business. Scanning them turned a
    developer's own environment into a false-positive failure. Any directory
    that owns a `pyvenv.cfg` is a virtualenv and is skipped regardless of name.
    """
    for dirpath, dirnames, filenames in os.walk(REPO):
        here = Path(dirpath)
        dirnames[:] = sorted(
            d for d in dirnames
            if d not in SKIP_DIRS
            and not d.endswith(".egg-info")
            and not (here / d / "pyvenv.cfg").exists()
        )
        for name in sorted(filenames):
            if name.endswith(".py"):
                yield here / name


class TestRepoHygiene(unittest.TestCase):
    def test_dead_camera_stubs_removed(self):
        self.assertFalse((REPO / "camera" / "pipeline.py").exists())

    def test_camera_device_is_the_frame_source_module(self):
        self.assertGreater((REPO / "camera" / "device.py").stat().st_size, 0)

    def test_legacy_hardware_helpers_moved(self):
        for name in ("pipeline_builder.py", "stereo_pipeline.py"):
            self.assertFalse((REPO / "camera" / name).exists(), name)
            self.assertTrue((REPO / "camera" / "legacy" / name).exists(), name)
        self.assertTrue((REPO / "camera" / "legacy" / "__init__.py").exists())

    def test_no_test_scripts_at_repo_root(self):
        self.assertEqual(sorted(p.name for p in REPO.glob("test_*.py")), [])
        self.assertTrue((REPO / "tests" / "test_sprint4_logic.py").exists())

    def test_nothing_imports_the_moved_modules_from_old_path(self):
        pat = re.compile(r"(from|import)\s+camera\.(pipeline_builder|stereo_pipeline)\b")
        offenders = [str(p.relative_to(REPO)) for p in py_files()
                     if pat.search(p.read_text(encoding="utf8"))]
        self.assertEqual(offenders, [])

    def test_no_python_312_only_fstrings(self):
        offenders = []
        for p in py_files():
            if p == Path(__file__).resolve():   # this file contains the pattern itself
                continue
            for n, line in enumerate(p.read_text(encoding="utf8").splitlines(), 1):
                if NESTED_FSTRING.search(line):
                    offenders.append(f"{p.relative_to(REPO)}:{n}")
        self.assertEqual(offenders, [], "nested same-quote f-strings need Python 3.12")


if __name__ == "__main__":
    unittest.main(verbosity=2)
