"""Measure two independently compiled, pinned 564G executables."""

import http.client
import os
from pathlib import Path
import sys
from urllib.parse import urlsplit
from zipfile import ZipFile

from compare import win64_subsystem
import measure


HOST = "release-assets.githubusercontent.com"
ASSET_PATH = "/github-production-release-asset/1506284653/"
ZIP_SHA = "c880d7c0966eaccbcaae0bccb718e2d8d4d5e6bb9d4d24b7b62fa6d3df6b4194"
CONSOLE_SHA = "c273aba80880582d4c9c0b30c6f0e95a4c7095ee22f6f5ed3b7a8b989d3ae733"
GUI_SHA = "f9badf686d3f8353bfaf53b5626d5e03851b2d5a463c9709936f1cebad348e21"
SECONDS = 20


def download(url, archive):
    # The short-lived URL stays out of command lines, logs and the probe step.
    try:
        link = urlsplit(url)
        if (link.scheme != "https" or link.netloc != HOST or not link.query
                or not link.path.startswith(ASSET_PATH)):
            raise ValueError
        conn = http.client.HTTPSConnection(HOST, timeout=25)
        try:
            conn.request("GET", link.path + "?" + link.query)
            response = conn.getresponse()
            if response.status != 200:
                raise ValueError
            data = response.read(25000001)
            if len(data) > 25000000:
                raise ValueError
        finally:
            conn.close()
    except (ValueError, OSError, http.client.HTTPException):
        raise SystemExit("564G staging unavailable. Check the temporary download secret.") from None
    archive.write_bytes(data)
    measure.verify(archive, ZIP_SHA)


def prepare_pair(folder):
    console, gui = folder / "console.exe", folder / "gui.exe"
    for exe, digest, subsystem in [(console, CONSOLE_SHA, 3), (gui, GUI_SHA, 2)]:
        measure.verify(exe, digest)
        if win64_subsystem(exe.read_bytes()) != subsystem:
            raise ValueError(f"Unexpected Windows subsystem for {exe.name}")
    return [
        ("console-1", console, CONSOLE_SHA, "standard"),
        ("gui-1", gui, GUI_SHA, "standard"),
        ("gui-2", gui, GUI_SHA, "standard"),
        ("console-2", console, CONSOLE_SHA, "standard"),
    ]


def fetch(folder):
    folder.mkdir()
    archive = folder / "pair.zip"
    download(os.environ.pop("PAIR_URL", ""), archive)
    with ZipFile(archive) as package:
        if sorted(package.namelist()) != ["console.exe", "gui.exe"]:
            raise ValueError("Expected exactly the two reviewed 564G builds")
        for name in package.namelist():
            (folder / name).write_bytes(package.read(name))
    prepare_pair(folder)
    print("Verified both 564G builds and their console and GUI subsystems.")


def main():
    measure.require_hosted()
    folder = Path(os.environ["RUNNER_TEMP"]) / "templot-564g" / "builds"
    if sys.argv[1:] == ["fetch"]:
        folder.parent.mkdir()
        fetch(folder)
        return
    measure.report(prepare_pair(folder), "Two Win64 builds from the same 564G source. "
                   "Console (-WC) and graphical (-WG), both with the default launch flags.",
                   SECONDS, version="564G")


if __name__ == "__main__":
    main()
