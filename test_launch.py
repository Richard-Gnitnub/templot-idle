"""Exercise the prebuilt F9 experiment without the private binaries."""

import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET

import builds
import launch
import measure
from test_compare import image


PLAIN = b'[TMainIDE.DoRunProjectWithoutDebug] ExeCmdLine="templot_5.exe"'
DEBUG = b'[TMainIDE.DoRunProjectWithDebug] Debugger=TFpDebugDebugger'


class LaunchTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.root = self.base / "templot-564g" / "builds"
        self.ide = self.root / "app"
        self.ide.mkdir(parents=True)
        (self.ide / "environmentoptions.xml").write_text(
            '<CONFIG dir="%LazDir%" compiler="%FpcBinDir%" temp="%Temp%"/>')
        for folder, name, data, module, key in [
                (self.root, "gui.exe", image(2), builds, "READER_GUI_SHA"),
                (self.root, "console.exe", image(3), builds, "READER_CONSOLE_SHA"),
                (self.ide, "lazarus.exe", b"IDE", launch, "IDE_SHA")]:
            (folder / name).write_bytes(data)
            stub = patch.object(module, key, hashlib.sha256(data).hexdigest())
            stub.start()
            self.addCleanup(stub.stop)

    def test_changed_ide_or_wrong_subsystem_rejected(self):
        builds.verify_launch(self.root)
        (self.root / "gui.exe").write_bytes(image(3))
        with patch.object(builds, "READER_GUI_SHA", builds.READER_CONSOLE_SHA):
            with self.assertRaisesRegex(ValueError, "subsystem"):
                builds.verify_launch(self.root)
        (self.ide / "lazarus.exe").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "lazarus.exe"):
            builds.verify_launch(self.root)

    def test_route_requires_unambiguous_evidence(self):
        for mode, log in [("direct", b""), ("ide", PLAIN), ("debug", DEBUG)]:
            launch.verify_route(log, mode)
        for mode, log in [("direct", DEBUG), ("ide", b""), ("ide", DEBUG), ("debug", PLAIN),
                          ("debug", PLAIN + DEBUG), ("ide", PLAIN * 2), ("unknown", b"")]:
            with self.subTest(mode=mode, log=log), self.assertRaises(ValueError):
                launch.verify_route(log, mode)

    def test_experiment_checks_every_launch_in_the_same_empty_directory(self):
        seen = self.simulate_launches("Lazarus-564G")
        self.assertEqual(seen, [(False, "direct"), (False, "ide"), (False, "debug"),
                                (True, "direct"), (True, "ide"),
                                (False, "debug"), (False, "ide"), (False, "direct")])

    def test_hidden_parent_selects_input_and_preserves_gui_target(self):
        seen = self.simulate_launches("Hidden-input-564G")
        self.assertEqual(seen, [
            (False, "ide", "console"), (False, "ide", "nul"),
            (False, "ide", "nul"), (False, "ide", "console"),
            (False, "direct", "console"), (False, "direct", "nul"),
            (True, "direct", "nul"), (True, "direct", "console")])

    def test_parent_checks_distinguish_unattached_from_missing_evidence(self):
        records = [b"PROBE stage=console-hidden", b"PROBE stage=input-console",
                   b"PARENT f9 1 0 -1", b"PARENT start 1 0 0", b"PARENT end 1 0 0"]
        parent = launch.check_parent(records, "ide", "console")
        self.assertEqual(parent["attached"]["start"], {"ide": 0, "templot": 0})
        for lines in (records[:-1], records[1:], records + [records[-1]],
                      records[:-1] + [b"PARENT end 0 0 0"],
                      records[:-1] + [b"PARENT start 1 0 0"]):
            with self.subTest(lines=lines), self.assertRaises(ValueError):
                launch.check_parent(lines, "ide", "console")
        with self.assertRaises(ValueError):
            launch.check_parent(records, "ide", "nul")

    def simulate_launches(self, experiment):
        seen = []
        folder = self.root.parent / "current" / "TEMPLOT_DEV"

        def simulate(cmd, cwd, **kw):
            self.assertEqual(cwd, folder)
            target, mode, seconds = cmd[1:4]
            self.assertEqual(Path(target), folder / "templot_5.exe")
            self.assertEqual(seconds, "10")
            hidden = experiment == "Hidden-input-564G"
            tail = [] if mode == "direct" else [str(self.ide / "lazarus.exe")]
            if hidden:
                tail.append(cmd[-1])
            self.assertEqual(cmd[4:], tail)
            self.assertFalse((cwd / "ide.log").exists())
            opts = ET.parse(cwd / "launch.lpi").find("CompilerOptions")
            self.assertEqual(opts.find("Target/Filename").get("Value"), "templot_5.exe")
            self.assertEqual(opts.find("CompileReasons").get("Run"), "False")
            self.assertEqual(opts.find(".//RunWithoutDebug").get("Value"), str(mode != "debug"))
            console = Path(target).read_bytes() == image(3)
            self.assertEqual(opts.find(".//GraphicApplication").get("Value"), str(not console))
            seen.append((console, mode, cmd[-1]) if hidden else (console, mode))
            parent = []
            if hidden:
                parent = [b"PROBE stage=console-hidden", b"PROBE stage=input-" + cmd[-1].encode()]
                if mode == "ide":
                    parent.append(b"PARENT f9 1 0 -1")
                parent.extend([b"PARENT start 1 -1 0", b"PARENT end 1 -1 0"])
            if mode != "direct":
                (cwd / "ide.log").write_bytes(DEBUG if mode == "debug" else PLAIN)
            trace = [564001, int(console), 10000000, 55] + [0] * 29
            reader = [564002, 45, 2, 2, 1] + [0] * 14
            result = dict(status="ok", mode=mode, foreground=True, stage="trackpad",
                          cpu_seconds=0.1, seconds=10, logical_cpus=4)
            child.stdout = parent + [b"MEASURE", b"FINISHED",
                            ("TRACE " + " ".join(map(str, trace))).encode(),
                            ("READER " + " ".join(map(str, reader))).encode(),
                            json.dumps(result).encode()]
            return proc

        summary = self.base / "summary.md"
        with patch.dict(os.environ, {"IDLE_EXPERIMENT": experiment,
                                     "GITHUB_STEP_SUMMARY": str(summary), "RUNNER_TEMP": str(self.base)}), \
                patch.object(measure, "require_hosted"), patch.object(measure, "WINE", False), \
                patch("sys.platform", "win32"), patch("sys.argv", ["builds.py"]), \
                patch("sys.stdout", new_callable=io.StringIO), \
                patch.object(measure.subprocess, "Popen") as mock:
            proc = mock.return_value
            child = proc.__enter__.return_value
            child.returncode = 0
            mock.side_effect = simulate
            builds.main()
        self.assertEqual(summary.read_text(encoding="utf-8").count("| trackpad |"), 8)
        return seen

    def test_temporary_file_lock_does_not_change_next_run_path(self):
        (self.root / "current").mkdir()
        with patch.object(Path, "rename", autospec=True) as move, patch("launch.time.sleep"):
            move.side_effect = [PermissionError(), None]
            launch.retire_sample(self.root, "trial")
            self.assertEqual(move.call_count, 2)
            self.assertEqual(move.call_args_list[0], move.call_args_list[1])
            self.assertEqual(move.call_args.args, (self.root / "current", self.root / "trial"))
