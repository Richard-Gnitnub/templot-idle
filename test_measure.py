"""Offline self-checks. No network, Templot installation or CPU test."""

import hashlib
import io
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import tempfile
import unittest
from unittest.mock import patch

import measure


class MeasurementTests(unittest.TestCase):
    def test_process_name_and_ticks(self):
        # Linux comm can contain spaces and a closing parenthesis.
        stat = "14 (test ) a) S " + "0 " * 10 + "32 18 " + "0 " * 6 + "789"
        self.assertEqual(measure.stat_fields(stat), (789, 50))

    def test_linux_tick_calculation(self):
        samples = [("2", 900, 13, 5.0), ("2", 900, 413, 13.0)]
        self.assertEqual(measure.linux_times(samples, 100), (4.0, 8.0))
        self.assertEqual(measure.percentages(4.0, 8.0, 4), (50.0, 12.5))

    def test_ambiguous_pid_and_reuse(self):
        first = ("2", 900, 13, 5.0)
        for samples in ([], [first, None], [first, ("2", 912, 14, 13.0)],
                        [first, ("3", 900, 14, 13.0)]):
            with self.assertRaises(ValueError):
                measure.linux_times(samples, 100)

    def test_elapsed_time_and_capacity(self):
        for inputs in [(-1, 8, 1), (0, 0, 4), (0, 5, 4), (0, 8, 0), (20, 8, 2)]:
            with self.assertRaises(ValueError):
                measure.percentages(*inputs)
        self.assertEqual(measure.percentages(0, 8, 4), (0, 0))
        self.assertEqual(measure.percentages(8, 8, 4), (100, 25))

    def test_modified_file_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "file"
            path.write_bytes(b"original")
            digest = hashlib.sha256(b"original").hexdigest()
            measure.verify(path, digest)
            path.write_bytes(b"Original")
            with self.assertRaises(ValueError):
                measure.verify(path, digest)

    def test_extractor_uses_native_path_separator(self):
        # Windows innoextract 1.9 silently skips a forward-slash filter.
        for wine, root, pattern in (
            (False, PureWindowsPath(r"C:\temp"), r"app\templot_5.exe"),
            (True, PurePosixPath("/tmp"), "app/templot_5.exe"),
        ):
            with self.subTest(wine=wine), patch.object(measure, "WINE", wine), \
                    patch.object(measure, "fetch"), patch.object(measure, "ZipFile"), \
                    patch.object(measure.subprocess, "run") as run, \
                    patch.object(measure, "verify") as verify:
                exe = measure.prepare(root)
                args = run.call_args.args[0]
                self.assertEqual(str(args[args.index("-I") + 1]), pattern)
                self.assertEqual(exe, root / "app" / "templot_5.exe")
                verify.assert_called_once_with(exe, measure.EXE_SHA)

    def test_local_run_refused(self):
        with patch.dict(os.environ, {}, clear=True), self.assertRaises(SystemExit):
            measure.main()

    def test_notice_log_excludes_free_text_and_never_counts_as_a_sample(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(
            measure.subprocess, "Popen"
        ) as launch, patch("sys.stdout", new_callable=io.StringIO) as log:
            exe = Path(folder) / "app" / "templot_5.exe"
            exe.parent.mkdir()
            exe.write_bytes(b"fixture")
            child = launch.return_value.__enter__.return_value
            child.returncode = 0
            child.stdout = [
                b"private dialog text\r\n",
                b"PROBE title=private\r\n",
                b"PROBE title=Templot private data\r\n",
                b"PROBE control=button id=1 label=OK\r\n",
                b"PROBE timeout_ms=32000 stage=notice\r\n",
                b'{"status":"inconclusive","mode":"hidden","stage":"notice","error":0}\n',
            ]
            with patch.object(measure, "EXE_SHA", hashlib.sha256(b"fixture").hexdigest()):
                self.assertEqual(measure.run_case(exe, "hidden"), ("notice", None))
            self.assertEqual(log.getvalue().splitlines(), [
                "[hidden] control=button id=1 label=OK",
                "[hidden] timeout_ms=32000 stage=notice",
            ])
