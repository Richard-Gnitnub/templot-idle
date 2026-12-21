"""Check the numeric trace contract without Templot or a desktop."""

import hashlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import builds
import idle_trace
import measure
from test_compare import image


def record(console=1):
    # 8 callbacks, 8 completed waits and 5 timer ticks. Use literal field
    # positions to catch mistakes in the decoder's names and units.
    return (f"TRACE 564001 {console} 10000000 8 0 0 0 8 0 0 8 0 8 8 0 0 0 9800000 0 "
            "0 0 5 0 0 3 0 5 120000 0 8 16 0 300000").encode()


class TraceTests(unittest.TestCase):
    def test_units_and_wine_thread_time(self):
        data = idle_trace.decode([record()], "console-1", False)
        self.assertEqual((data["calls"], data["timer"], data["lamp"]), (8, 5, 5))
        self.assertIn("0.980 | 0.012 | 0.030", "\n".join(idle_trace.table({"console-1": data})))
        wine = idle_trace.decode([record(0)], "gui-2", True)
        self.assertIsNone(wine["thread_100ns"])

    def test_linux_leader_is_bound_to_the_same_process(self):
        stat = "14 (exe) S " + "0 " * 10 + "32 18 " + "0 " * 6 + "789"
        with patch.object(Path, "read_text", return_value=stat), patch("time.monotonic", return_value=42):
            self.assertEqual(measure.leader_sample(("14", 789, 99, 41)), ("14", 789, 50, 42))
            with self.assertRaises(ValueError):
                measure.leader_sample(("14", 788, 99, 41))
        self.assertIsNone(measure.leader_sample(None))

    def test_reject_missing_duplicate_corrupt_or_mismatched_trace(self):
        good = record()
        for lines in [[], [good, good], [record(0)], [good[:-7]], [good + b" extra"],
                      [good.replace(b"564001", b"564000")], [good.replace(b"10000000", b"0")],
                      [good.replace(b"8 8 0 0", b"8 18 0 0")],
                      [b"TRACE 564001 1 10000000" + b" 0" * 30]]:
            with self.subTest(lines=lines), self.assertRaises(ValueError):
                idle_trace.decode(lines, "console-1", False)

    def test_trace_builds_pinned_separately(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, number in [("console", 3), ("gui", 2)]:
                (root / (name + ".exe")).write_bytes(image(number))
            with patch.object(builds, "TRACE_CONSOLE_SHA", hashlib.sha256(image(3)).hexdigest()), \
                    patch.object(builds, "TRACE_GUI_SHA", hashlib.sha256(image(2)).hexdigest()):
                cases = builds.prepare_pair(root, trace=True)
                self.assertEqual([c[3] for c in cases], ["trace"] * 4)
                with self.assertRaises(ValueError):
                    builds.prepare_pair(root)

    def test_missing_trace_invalidates_an_otherwise_good_sample(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(measure, "WINE", False), \
                patch("subprocess.Popen") as launch, patch("sys.stdout", new_callable=io.StringIO):
            app = Path(tmp) / "pair" / "console.exe"
            app.parent.mkdir()
            app.write_bytes(b"fixture")
            child = launch.return_value.__enter__.return_value
            child.returncode = 0
            child.stdout = [b"MEASURE", b"FINISHED",
                            b'{"status":"ok","mode":"trace","foreground":true,"stage":"trackpad",'
                            b'"cpu_seconds":0.1,"seconds":20,"logical_cpus":4}']
            traces = {}
            kwargs = dict(duration=20, expected_sha=hashlib.sha256(app.read_bytes()).hexdigest(),
                          traces=traces)
            with self.assertRaises(ValueError):
                measure.run_case(app, "trace", sample="console-1", **kwargs)
            self.assertFalse(traces)
            child.stdout.insert(2, record())
            stage, _ = measure.run_case(app, "trace", sample="console-2", **kwargs)
            self.assertEqual((stage, traces["console-2"]["calls"]), ("trackpad", 8))
