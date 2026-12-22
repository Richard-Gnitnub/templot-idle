"""Measure independently compiled, pinned 564G executables."""

import http.client
import os
from pathlib import Path
import sys
from urllib.parse import urlsplit
from zipfile import ZipFile

from compare import win64_subsystem
import launch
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
READER_ZIP_SHA = "a46dc0b29e6bcb27304ee1a3ad010fd90fd2dfac1af88123a0c94dbc4bab983f"
READER_CONSOLE_SHA = "117877e2794e2b41d160e4112f8445b01352159bf64cd18015fe196433e3094b"
READER_GUI_SHA = "81ea99d514158748543b6a7133fdddf9c43fa40a12e2ed3e5d885bccd421a65c"
LAUNCH_ZIP_SHA = "07cecbf93581a9a5f392a4a121b249fc3d298b8ce8420992fea8c4186c021f83"
SECONDS = 20


def download(url, archive, *, trace=False, outline=False, reader=False, ide=False):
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
            limit = 27_458_811 if ide else 25_000_000
            data = response.read(limit + 1)
            if len(data) > limit:
                raise ValueError
        finally:
            conn.close()
    except (ValueError, OSError, http.client.HTTPException):
        raise SystemExit("564G staging unavailable. Check the temporary download secret.") from None
    archive.write_bytes(data)
    expected = TRACE_ZIP_SHA if trace else ZIP_SHA
    if outline:
        expected = OUTLINE_ZIP_SHA
    if reader:
        expected = READER_ZIP_SHA
    measure.verify(archive, LAUNCH_ZIP_SHA if ide else expected)


def prepare_pair(folder, *, trace=False, outline=False, reader=False):
    """Run each build twice, reversing the order for the second pass."""
    trace = trace or outline
    mode = "trace" if trace else "standard"
    console_sha, gui_sha = (TRACE_CONSOLE_SHA, TRACE_GUI_SHA) if trace else (CONSOLE_SHA, GUI_SHA)
    if reader:
        console_sha, gui_sha = READER_CONSOLE_SHA, READER_GUI_SHA
        mode = "reader"
    builds = [("console", console_sha, 3), ("gui", gui_sha, 2)]
    if outline or reader:
        builds.append(("trimmed", TRIMMED_SHA, 2))
    for name, digest, subsystem in builds:
        exe = folder / (name + ".exe")
        measure.verify(exe, digest)
        if win64_subsystem(exe.read_bytes()) != subsystem:
            raise ValueError(f"Unexpected Windows subsystem for {exe.name}")
    return [(f"{name}-{trial}", folder / (name + ".exe"), digest,
             "trace" if name == "trimmed" else mode)
            for trial, order in [(1, builds), (2, reversed(builds))]
            for name, digest, _ in order]


def fetch(folder, *, trace=False, outline=False, reader=False):
    folder.mkdir()
    archive = folder / "pair.zip"
    download(os.environ.pop("PAIR_URL", ""), archive, trace=trace, outline=outline, reader=reader)
    with ZipFile(archive) as package:
        expected = ["console.exe", "gui.exe"]
        if outline or reader:
            expected.append("trimmed.exe")
        if sorted(package.namelist()) != expected:
            raise ValueError("Expected exactly the reviewed 564G builds")
        for name in package.namelist():
            (folder / name).write_bytes(package.read(name))
    prepare_pair(folder, trace=trace, outline=outline, reader=reader)
    print(f"Verified {len(expected)} 564G builds and their console and GUI subsystems.")


def verify_launch(folder):
    measure.verify(folder / "app" / "lazarus.exe", launch.IDE_SHA)
    for name, digest, subsystem in [("gui.exe", READER_GUI_SHA, 2),
                                    ("console.exe", READER_CONSOLE_SHA, 3)]:
        exe = folder / name
        measure.verify(exe, digest)
        if win64_subsystem(exe.read_bytes()) != subsystem:
            raise ValueError("Unexpected launch target subsystem")


def fetch_launch(folder):
    folder.mkdir(parents=True)
    archive = folder / "launch.zip"
    download(os.environ.pop("PAIR_URL", ""), archive, ide=True)
    # Extract only after the complete, fixed archive has passed SHA-256 validation.
    with ZipFile(archive) as package:
        package.extractall(folder)
    verify_launch(folder)
    ide = folder / "app"
    (ide / launch.BIN / "fpc.cfg").write_text(f"-Fu{ide / launch.RTL}\n")
    print("Verified Lazarus 4.2 and both instrumented Templot builds.")


def main():
    measure.require_hosted()
    experiment = os.getenv("IDLE_EXPERIMENT")
    trace = experiment == "Trace-564G"
    outline = experiment == "Outline-564G"
    reader = experiment == "Reader-564G"
    folder = Path(os.environ["RUNNER_TEMP"]) / "templot-564g" / "builds"
    if experiment in ("Lazarus-564G", "Hidden-input-564G"):
        if sys.platform != "win32":
            raise SystemExit("This comparison needs the Windows runner.")
        if sys.argv[1:] == ["fetch"]:
            fetch_launch(folder)
            return
        verify_launch(folder)
        if experiment == "Hidden-input-564G":
            cases = launch.hidden_cases(folder, READER_GUI_SHA, READER_CONSOLE_SHA)
            measure.report(cases, "Hidden launcher console. Pass CONIN$ or NUL to Lazarus F9 "
                           "or directly to Templot. The reader reports the input it received.",
                           10, version="564G")
            return
        cases = launch.cases(folder, READER_GUI_SHA, READER_CONSOLE_SHA)
        measure.report(cases, "Direct launch, Lazarus 4.2 F9 without debugging (ide) "
                       "and F9 with FpDebug (debug).", 10, version="564G")
        return
    if sys.argv[1:] == ["fetch"]:
        folder.parent.mkdir()
        fetch(folder, trace=trace, outline=outline, reader=reader)
        return
    cases = prepare_pair(folder, trace=trace, outline=outline, reader=reader)
    if reader:
        measure.report(cases, "564G WinEvent input reader with and without a terminal. "
                       "The unchanged trimmed control has no reader.", 10, version="564G")
    elif outline:
        measure.report(cases, "564G console control, GUI control and GUI without the two Outline "
                       "imports (trimmed). All three use the same idle counters.", 10, version="564G")
    else:
        measure.report(cases, "Two Win64 builds from the same 564G source. "
                       "Console (-WC) and graphical (-WG), both with the default launch flags.",
                       SECONDS, version="564G")


if __name__ == "__main__":
    main()
