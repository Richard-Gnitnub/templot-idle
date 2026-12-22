"""Exercise the hosted 564G workflow with synthetic executables only."""

import hashlib
import io
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import builds
import measure
from test_compare import image


def sha(data):
    return hashlib.sha256(data).hexdigest()


class BuildTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "builds"
        self.pair = {"console.exe": image(3) + b"first", "gui.exe": image(2) + b"second"}
        self.secret = f"https://{builds.HOST}{builds.ASSET_PATH}example?token=temporary"
        for name, value in [("CONSOLE_SHA", sha(self.pair["console.exe"])),
                            ("GUI_SHA", sha(self.pair["gui.exe"]))]:
            stub = patch.object(builds, name, value)
            stub.start()
            self.addCleanup(stub.stop)

    def stage(self, *, corrupt=False, outline=False, reader=False):
        archive_key = "OUTLINE_ZIP_SHA" if outline else "ZIP_SHA"
        if reader:
            archive_key = "READER_ZIP_SHA"
        buf = io.BytesIO()
        with ZipFile(buf, "w") as archive:
            for name, data in self.pair.items():
                archive.writestr(name, data)
        body = buf.getvalue()
        with patch.dict(os.environ, {"PAIR_URL": self.secret}), \
                patch("http.client.HTTPSConnection") as conn, \
                patch.object(builds, archive_key, sha(body)), \
                patch("sys.stdout", new_callable=io.StringIO) as output:
            response = conn.return_value.getresponse.return_value
            response.status = 200
            response.read.return_value = body + b"changed" if corrupt else body
            builds.fetch(self.root, outline=outline, reader=reader)
            self.assertNotIn("PAIR_URL", os.environ)
            self.assertNotIn("token", output.getvalue())
            conn.return_value.close.assert_called_once()

    def test_source_build_order_and_fresh_verification(self):
        self.stage()
        cases = builds.prepare_pair(self.root)
        self.assertEqual([c[0] for c in cases], ["console-1", "gui-1", "gui-2", "console-2"])
        for (_, exe, digest, mode), name in zip(cases, ["console", "gui", "gui", "console"]):
            self.assertEqual(mode, "standard")
            self.assertEqual(exe.read_bytes(), self.pair[name + ".exe"])
            measure.verify(exe, digest)
        (self.root / "gui.exe").write_bytes(image(2))
        with self.assertRaises(ValueError):
            builds.prepare_pair(self.root)

    def outline_fixture(self):
        self.pair["trimmed.exe"] = image(2) + b"third"
        for key, name in [("TRACE_CONSOLE_SHA", "console.exe"), ("TRACE_GUI_SHA", "gui.exe"),
                          ("TRIMMED_SHA", "trimmed.exe")]:
            stub = patch.object(builds, key, sha(self.pair[name]))
            stub.start()
            self.addCleanup(stub.stop)

    def test_outline_comparison(self):
        self.outline_fixture()
        temp = self.root.parent
        self.root = temp / "templot-564g" / "builds"
        self.root.parent.mkdir()
        self.stage(outline=True)
        with patch.dict(os.environ, {"IDLE_EXPERIMENT": "Outline-564G",
                                    "RUNNER_TEMP": str(temp)}), \
                patch.object(measure, "require_hosted"), patch.object(measure, "report") as report, \
                patch("sys.argv", ["builds.py"]):
            builds.main()
        cases, _, seconds = report.call_args.args
        self.assertEqual(seconds, 10)
        self.assertEqual([case[0] for case in cases],
                         ["console-1", "gui-1", "trimmed-1", "trimmed-2", "gui-2", "console-2"])
        for label, exe, digest, mode in cases:
            self.assertEqual(mode, "trace")
            self.assertEqual(exe.name, label.split("-")[0] + ".exe")
            self.assertEqual(sha(exe.read_bytes()), digest)
        (self.root / "trimmed.exe").write_bytes(self.pair["gui.exe"])
        with self.assertRaises(ValueError):
            builds.prepare_pair(self.root, outline=True)

    def test_reader_builds_keep_trimmed_control_out_of_reader_mode(self):
        self.pair["trimmed.exe"] = image(2) + b"third"
        with patch.object(builds, "READER_CONSOLE_SHA", sha(self.pair["console.exe"])), \
                patch.object(builds, "READER_GUI_SHA", sha(self.pair["gui.exe"])), \
                patch.object(builds, "TRIMMED_SHA", sha(self.pair["trimmed.exe"])):
            self.stage(reader=True)
            cases = builds.prepare_pair(self.root, reader=True)
            self.assertEqual([(c[0], c[3]) for c in cases], [
                ("console-1", "reader"), ("gui-1", "reader"), ("trimmed-1", "trace"),
                ("trimmed-2", "trace"), ("gui-2", "reader"), ("console-2", "reader")])
            with self.assertRaises(ValueError):
                builds.prepare_pair(self.root, outline=True)
            (self.root / "gui.exe").write_bytes(self.pair["trimmed.exe"])
            with self.assertRaises(ValueError):
                builds.prepare_pair(self.root, reader=True)

    def test_outline_missing_candidate(self):
        self.outline_fixture()
        del self.pair["trimmed.exe"]
        with self.assertRaises(ValueError):
            self.stage(outline=True)

    def test_outline_candidate_must_be_graphical(self):
        self.outline_fixture()
        self.pair["trimmed.exe"] = image(3)
        with patch.object(builds, "TRIMMED_SHA", sha(image(3))), self.assertRaises(ValueError):
            self.stage(outline=True)

    def test_outline_wrong_control(self):
        self.outline_fixture()
        self.pair["gui.exe"] = self.pair["trimmed.exe"]
        with self.assertRaises(ValueError):
            self.stage(outline=True)

    def test_modified_download_rejected_before_extraction(self):
        with self.assertRaises(ValueError):
            self.stage(corrupt=True)
        self.assertFalse((self.root / "console.exe").exists())

    def test_incomplete_pair_rejected(self):
        del self.pair["gui.exe"]
        with self.assertRaises(ValueError):
            self.stage()

    def test_console_mislabelled_as_gui_rejected_even_with_matching_hash(self):
        self.pair["gui.exe"] = image(3)
        with patch.object(builds, "GUI_SHA", sha(image(3))), self.assertRaises(ValueError):
            self.stage()

    def test_secret_required_and_host_restricted(self):
        for url in ["", self.secret.replace("https:", "http:"),
                    self.secret.replace(builds.HOST, "other.invalid"),
                    self.secret.replace(builds.ASSET_PATH, "/other/")]:
            with patch("http.client.HTTPSConnection") as conn, self.assertRaises(SystemExit) as e:
                builds.download(url, self.root)
            conn.assert_not_called()
            self.assertNotIn("token", str(e.exception))

    def test_manual_jobs_only(self):
        with patch.dict(os.environ, {}, clear=True), self.assertRaises(SystemExit):
            builds.main()
