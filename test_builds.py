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

    def stage(self, *, corrupt=False):
        buf = io.BytesIO()
        with ZipFile(buf, "w") as archive:
            for name, data in self.pair.items():
                archive.writestr(name, data)
        body = buf.getvalue()
        with patch.dict(os.environ, {"PAIR_URL": self.secret}), \
                patch("http.client.HTTPSConnection") as conn, \
                patch.object(builds, "ZIP_SHA", sha(body)), \
                patch("sys.stdout", new_callable=io.StringIO) as output:
            response = conn.return_value.getresponse.return_value
            response.status = 200
            response.read.return_value = body + b"changed" if corrupt else body
            builds.fetch(self.root)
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
