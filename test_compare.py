"""Offline comparison checks with synthetic headers. No Templot files."""

import hashlib
import io
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

import compare
import measure


def image(subsystem):
    data = bytearray(512)
    data[:2] = b"MZ"
    struct.pack_into("<I", data, 60, 128)
    data[128:132] = b"PE\0\0"
    struct.pack_into("<H", data, 132, 0x8664)
    struct.pack_into("<H", data, 148, 240)
    struct.pack_into("<H", data, 152, 0x20B)
    struct.pack_into("<H", data, 220, subsystem)
    return bytes(data)


class PairTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.exe = self.root / "app" / "templot_5.exe"
        self.exe.parent.mkdir()
        self.exe.write_bytes(image(3))
        for module, key, mode in [(measure, "EXE_SHA", 3), (compare, "GUI_SHA", 2)]:
            digest = hashlib.sha256(image(mode)).hexdigest()
            stub = patch.object(module, key, digest)
            stub.start()
            self.addCleanup(stub.stop)

    def test_pair_order_and_bytes(self):
        with patch("sys.stdout", new_callable=io.StringIO):
            cases = compare.prepare_pair(self.exe)
        self.assertEqual([c[0] for c in cases], ["console-1", "gui-1", "gui-2", "console-2"])
        for (_, exe, digest, mode), expected in zip(cases, [3, 2, 2, 3]):
            self.assertEqual(exe.read_bytes(), image(expected))
            self.assertEqual(mode, "standard")
            self.assertEqual(compare.win64_subsystem(exe.read_bytes()), expected)
            measure.verify(exe, digest)
        self.assertEqual(self.exe.read_bytes(), image(3))

    def test_wrong_build_and_wrong_output_hash(self):
        self.exe.write_bytes(image(3) + b"changed")
        with self.assertRaises(ValueError):
            compare.prepare_pair(self.exe)
        self.assertFalse(self.exe.with_name("temporary-gui.exe").exists())
        self.exe.write_bytes(image(3))
        with patch.object(compare, "GUI_SHA", "0" * 64), self.assertRaises(ValueError):
            compare.prepare_pair(self.exe)

    def test_rejects_bad_header(self):
        for data in (b"", image(3)[:200], image(3).replace(b"PE", b"XX")):
            with self.assertRaises(ValueError):
                compare.win64_subsystem(data)

    def test_pair_never_runs_outside_actions(self):
        with patch.dict(os.environ, {}, clear=True), self.assertRaises(SystemExit):
            compare.main()

    def test_measurement_time_and_incomplete_pair(self):
        self.assertEqual(measure.percentages(10, 20, 4, compare.DURATION), (50, 12.5))
        with self.assertRaises(ValueError):
            measure.percentages(0, 8, 4, compare.DURATION)
        summary = self.root / "summary.md"
        with patch.dict(os.environ, {"GITHUB_STEP_SUMMARY": str(summary)}), \
                patch.object(measure, "require_hosted"), patch.object(measure, "WINE", False), \
                patch("sys.stdout", new_callable=io.StringIO), patch.object(measure, "run_case") as run:
            run.side_effect = [("trackpad", (0, 20, 4, 0, 0)), ("notice", None)] * 2
            with self.assertRaises(SystemExit):
                measure.report(compare.prepare_pair(self.exe), "Fixture", compare.DURATION)
            self.assertEqual(run.call_count, 4)
            self.assertTrue(all(c.kwargs["duration"] == 20 for c in run.call_args_list))
        self.assertEqual(summary.read_text(encoding="utf-8").count("Inconclusive, notice"), 2)
