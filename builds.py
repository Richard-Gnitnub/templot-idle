"""Measure independently compiled, pinned 564G executables."""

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
TRACE_ZIP_SHA = "f224d6c26363847ef5d88abb3fd5b1a7c62c25808f04ca78407d2bce38aa779e"
TRACE_CONSOLE_SHA = "1cc13894af97a6e30cb3f765f40e6b6e7dd39df076d483c3ed42282b011f5edd"
TRACE_GUI_SHA = "ebbac4384f2e628bb6320ac8042127ee790735ccf8674fb5b29379eeeaee86e8"
OUTLINE_ZIP_SHA = "0872605e848aa46391584b90c66d87dd37cfe02756da072e602784ea1f611955"
TRIMMED_SHA = "a5a95c16208b77512ef95242ed3614841e0735b3ba7d4081f8af21a721e225ff"
SECONDS = 20


def download(url, archive, *, trace=False, outline=False):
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
    expected = TRACE_ZIP_SHA if trace else ZIP_SHA
    measure.verify(archive, OUTLINE_ZIP_SHA if outline else expected)


def prepare_pair(folder, *, trace=False, outline=False):
    """Run each build twice, reversing the order for the second pass."""
    trace = trace or outline
    mode = "trace" if trace else "standard"
    console_sha, gui_sha = (TRACE_CONSOLE_SHA, TRACE_GUI_SHA) if trace else (CONSOLE_SHA, GUI_SHA)
    builds = [("console", console_sha, 3), ("gui", gui_sha, 2)]
    if outline:
        builds.append(("trimmed", TRIMMED_SHA, 2))
    for name, digest, subsystem in builds:
        exe = folder / (name + ".exe")
        measure.verify(exe, digest)
        if win64_subsystem(exe.read_bytes()) != subsystem:
            raise ValueError(f"Unexpected Windows subsystem for {exe.name}")
    return [(f"{name}-{trial}", folder / (name + ".exe"), digest, mode)
            for trial, order in [(1, builds), (2, reversed(builds))]
            for name, digest, _ in order]


def fetch(folder, *, trace=False, outline=False):
    folder.mkdir()
    archive = folder / "pair.zip"
    download(os.environ.pop("PAIR_URL", ""), archive, trace=trace, outline=outline)
    with ZipFile(archive) as package:
        expected = ["console.exe", "gui.exe"]
        if outline:
            expected.append("trimmed.exe")
        if sorted(package.namelist()) != expected:
            raise ValueError("Expected exactly the reviewed 564G builds")
        for name in package.namelist():
            (folder / name).write_bytes(package.read(name))
    prepare_pair(folder, trace=trace, outline=outline)
    print(f"Verified {len(expected)} 564G builds and their console and GUI subsystems.")


def main():
    measure.require_hosted()
    experiment = os.getenv("IDLE_EXPERIMENT")
    trace = experiment == "Trace-564G"
    outline = experiment == "Outline-564G"
    folder = Path(os.environ["RUNNER_TEMP"]) / "templot-564g" / "builds"
    if sys.argv[1:] == ["fetch"]:
        folder.parent.mkdir()
        fetch(folder, trace=trace, outline=outline)
        return
    cases = prepare_pair(folder, trace=trace, outline=outline)
    if outline:
        measure.report(cases, "564G console control, GUI control and GUI without the two Outline "
                       "imports (trimmed). All three use the same idle counters.", 10, version="564G")
    else:
        measure.report(cases, "Two Win64 builds from the same 564G source. "
                       "Console (-WC) and graphical (-WG), both with the default launch flags.",
                       SECONDS, version="564G")


if __name__ == "__main__":
    main()
