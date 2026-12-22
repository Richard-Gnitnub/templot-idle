"""Check the reader protocol and Linux task selection without launching Templot."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import reader


MIXED = b"READER 564002 77 2 3 1 10 1 6 2 1 10 4 5 1 6 87 9 8 12500000"


class ReaderTests(unittest.TestCase):
    def test_mixed_outcomes_and_cpu_units(self):
        d = reader.decode([MIXED])
        self.assertEqual((d["tid"], d["wait_invalid"], d["read_invalid"]), (77, 6, 5))
        self.assertEqual((d["wait_last_err"], d["read_last_err"]), (6, 87))
        self.assertEqual((d["wait_under_ms"], d["read_under_ms"]), (9, 8))
        self.assertEqual(d["worker_100ns"], 12500000)

    def test_blocked_worker_and_incomplete_call(self):
        blocked = b"READER 564002 77 2 2 1" + b" 0" * 13 + b" -1"
        self.assertEqual(reader.decode([blocked])["worker_100ns"], -1)
        edge = b"READER 564002 77 0 0 0 11 0 10 0 0 10 0 9 0 6 6 10 9 0"
        self.assertEqual(reader.decode([edge])["worker_100ns"], 0)

    def test_reject_format_header_ranges_and_counter_mismatches(self):
        cases = [[], [MIXED, MIXED], [MIXED + b" 0"], [MIXED.rsplit(b" ", 1)[0]],
                 [MIXED.replace(b"READER", b"TRACE")]]
        for index, value in [(1, 564001), (2, 0), (2, 2**32), (3, 3), (5, 2),
                             (6, 20), (12, 15), (15, -1), (17, 18), (18, 20),
                             (19, -2), (19, 2**64)]:
            parts = MIXED.split()
            parts[index] = str(value).encode()
            cases.append([b" ".join(parts)])
        for lines in cases:
            with self.subTest(lines=lines), self.assertRaises(ValueError):
                reader.decode(lines)

    def test_only_one_named_worker_in_same_process(self):
        point = ("14", 789, 99, 41)
        self.assertIsNone(reader.sample_linux(None))
        with tempfile.TemporaryDirectory() as folder, patch.object(reader, "PROC", Path(folder)), \
                patch("reader.time.monotonic", return_value=42):
            def task(path, name, start):
                target = Path(folder, path)
                target.mkdir(parents=True)
                stat = f"{target.name} ({name}) S " + "0 " * 10 + "32 18 " + "0 " * 6
                (target / "stat").write_text(stat + str(start))

            task("14", "templot_5.exe", 789)
            task("14/task/15", "T5WinEvent) other", 790)
            task("35/task/38", "T5WinEvent", 790)
            with self.assertRaises(ValueError):
                reader.sample_linux(point)
            task("14/task/17", "T5WinEvent", 794)
            self.assertEqual(reader.sample_linux(point), ("17", 794, 50, 42))
            with self.assertRaises(ValueError):
                reader.sample_linux(("14", 788, 99, 41))
            task("14/task/18", "T5WinEvent", 795)
            with self.assertRaises(ValueError):
                reader.sample_linux(point)

    def test_reader_sample_must_have_usable_thread_times(self):
        import hashlib
        import io
        import measure
        from test_idle_trace import record

        with tempfile.TemporaryDirectory() as tmp, patch.object(measure, "WINE", False), \
                patch("subprocess.Popen") as launch, patch("sys.stdout", new_callable=io.StringIO):
            app = Path(tmp) / "pair" / "gui.exe"
            app.parent.mkdir()
            app.write_bytes(b"test")
            child = launch.return_value.__enter__.return_value
            child.returncode = 0
            child.stdout = [b"MEASURE", b"FINISHED", record(0), MIXED,
                            b'{"status":"ok","mode":"reader","foreground":true,"stage":"trackpad",'
                            b'"cpu_seconds":1.3,"seconds":10,"logical_cpus":4}']
            traces = {}
            args = dict(duration=10, expected_sha=hashlib.sha256(b"test").hexdigest(), traces=traces)
            measure.run_case(app, "reader", sample="gui-1", **args)
            self.assertEqual(traces["gui-1"]["reader"]["cpu_seconds"], 1.25)
            self.assertIn("1.2500", "\n".join(reader.table(traces)))
            for num, ticks in enumerate([b"-1", b"85000000", b"missing"]):
                child.stdout[3] = MIXED.replace(b"12500000", ticks)
                with self.assertRaises(ValueError):
                    measure.run_case(app, "reader", sample="gui-bad" + str(num), **args)
            self.assertEqual(list(traces), ["gui-1"])
