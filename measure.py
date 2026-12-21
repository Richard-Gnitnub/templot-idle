"""One bounded 566d comparison per disposable GitHub-hosted runner."""

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from zipfile import ZipFile

INSTALLER = "https://c7514493.myzen.co.uk/downloads/templot_566d_setup.exe"
INSTALLER_SHA = "f8d0a42eafc8270fb6bd2dcac393b9f3f43847a04aa542c5d8b37d0ff713ba9e"
EXE_SHA = "9f54aff3c44be5844d75b9c1e5978ae9d603d3b9aa36172e0073deb900460a0b"
EXTRACTOR = "https://constexpr.org/innoextract/files/innoextract-1.9-windows.zip"
EXTRACTOR_SHA = "6989342c9b026a00a72a38f23b62a8e6a22cc5de69805cf47d68ac2fec993065"
WINE = sys.platform == "linux"
MODES = ("console", "hidden", "detached")
SECONDS = 8
PROBE_LOG = re.compile(
    rb"PROBE(?: (?:stage|control|id|label|candidates|matches|action|size|trackpad|"
    rb"panel|focus|elapsed_ms|settling_ms|timeout_ms)=[a-zA-Z0-9_-]+)+"
)


def verify(path, expected):
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError(f"{path.name} has changed. Review the build before using it.")


def fetch(url, path, expected):
    subprocess.run(
        ["curl", "-fsSL", "--proto", "=https", "--max-time", "30",
         "--retry", "1", "--max-filesize", "25000000", "-o", path, url],
        check=True, timeout=50,
    )
    verify(path, expected)


def prepare(root):
    """Extract just the reviewed executable. Never run the installer."""
    setup = root / "setup.exe"
    fetch(INSTALLER, setup, INSTALLER_SHA)
    if WINE:
        extract = "innoextract"
    else:
        package = root / "extractor.zip"
        fetch(EXTRACTOR, package, EXTRACTOR_SHA)
        with ZipFile(package) as z:
            extract = z.extract("innoextract.exe", root)
    exe = root / "app" / "templot_5.exe"
    # Windows innoextract requires backslashes even for an archive filter.
    pattern = str(exe.relative_to(root))
    subprocess.run([extract, "-s", "-e", "-I", pattern, setup],
                   cwd=root, check=True, timeout=20)
    verify(exe, EXE_SHA)
    return exe


def stat_fields(text):
    # After the final ')' the list starts at field 3. utime, stime, starttime.
    fields = text.rsplit(")", 1)[1].split()
    return int(fields[19]), int(fields[11]) + int(fields[12])


def sample_linux():
    """Use the Linux PID of Templot, never the Wine PID or helper process."""
    found = []
    for comm in Path("/proc").glob("[0-9]*/comm"):
        try:
            if comm.read_text(errors="replace").strip().lower() == "templot_5.exe":
                start, ticks = stat_fields(comm.with_name("stat").read_text())
                found.append((comm.parent.name, start, ticks, time.monotonic()))
        except (FileNotFoundError, PermissionError, ProcessLookupError):
            continue
    return found[0] if len(found) == 1 else None


def linux_times(points, hz):
    if len(points) != 2 or not all(points) or points[0][:2] != points[1][:2]:
        raise ValueError("Missing or ambiguous Linux process")
    (_, _, first, start), (_, _, last, end) = points
    return (last - first) / hz, end - start


def percentages(cpu, elapsed, cores):
    if not (SECONDS - 0.5 <= elapsed <= SECONDS + 1 and cores > 0
            and 0 <= cpu <= elapsed * cores + 0.1):
        raise ValueError("Invalid sample or duration")
    per_core = 100 * cpu / elapsed
    return per_core, per_core / cores


def run_case(exe, mode):
    folder = exe.parent.parent / mode / "TEMPLOT_DEV"
    for name in ("BOX-FILES", "SHAPE-FILES", "CUSTOM-3D-FILES", "STL-FILES-RAW",
                 "STL-FILES-FIXED", "IMAGE-FILES", "EMF-FILES", "PDF-FILES",
                 "SKETCHBOARD-FILES", "internal/dpi", "internal/dxf",
                 "internal/pre", "internal/hlp", "internal/fview", "internal/tile"):
        (folder / name).mkdir(parents=True)
    app = folder / exe.name
    shutil.copyfile(exe, app)
    verify(app, EXE_SHA)
    target = "Z:" + str(app).replace("/", "\\") if WINE else str(app)
    cmd = (["wine"] if WINE else []) + [
        str(Path("probe.exe").resolve()), target, mode, str(SECONDS)]
    markers, points, result = [], [], None
    # Stop a stalled probe. The workflow also caps the entire job.
    with subprocess.Popen(cmd, cwd=folder, stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as child:
        timer = threading.Timer(65, child.kill)
        timer.start()
        try:
            for raw in child.stdout:
                line = raw.strip()
                # Forward only structured probe diagnostics to the public log.
                if PROBE_LOG.fullmatch(line):
                    print(f"[{mode}] {line[6:].decode('ascii')}", flush=True)
                    continue
                if line in (b"MEASURE", b"FINISHED"):
                    markers.append(line)
                    if WINE:
                        points.append(sample_linux())
                if line.startswith(b'{"status":'):
                    result = json.loads(line)
            child.wait()
        finally:
            timer.cancel()
    if child.returncode or not result or result["mode"] != mode:
        print(f"[{mode}] probe exit={child.returncode} result={bool(result)}", flush=True)
        return "probe failed", None
    if result["status"] != "ok" or not result["foreground"] or result["stage"] != "trackpad":
        error = f' (error {result["error"]})' if result["error"] else ""
        return result["stage"] + error, None
    if markers != [b"MEASURE", b"FINISHED"]:
        return "invalid measurement markers", None
    if WINE:
        cpu, elapsed = linux_times(points, os.sysconf("SC_CLK_TCK"))
    else:
        cpu, elapsed = result["cpu_seconds"], result["seconds"]
    cores = os.cpu_count() if WINE else result["logical_cpus"]
    core, machine = percentages(cpu, elapsed, cores)
    return "trackpad", (cpu, elapsed, cores, core, machine)


def main():
    if (os.getenv("GITHUB_ACTIONS") != "true"
            or os.getenv("IDLE_RUNNER") != "github-hosted"
            or os.getenv("GITHUB_EVENT_NAME") != "workflow_dispatch"):
        raise SystemExit("Use Run workflow on a GitHub-hosted runner.")
    platform = "Ubuntu / Wine" if WINE else "Windows"
    rows = [f"## Templot 566d on {platform}", "",
            "| Launch | Result | CPU s | Elapsed s | Logical CPUs | One core | Whole machine |",
            "|---|---|---:|---:|---:|---:|---:|"]
    valid = 0
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
        exe = prepare(Path(temp).resolve())
        if WINE:
            subprocess.run(["wine", "wineboot.exe", "-i"], check=True, timeout=35)
        for mode in MODES:
            print(f"Testing {mode}", flush=True)
            try:
                stage, stats = run_case(exe, mode)
            except (ValueError, OSError, subprocess.SubprocessError) as error:
                print(f"{mode}: {error}")
                stage, stats = "invalid sample", None
            if stats is None:
                rows.append(f"| {mode} | Inconclusive, {stage} | — | — | — | — | — |")
            else:
                valid += 1
                cpu, duration, count, core, total = stats
                rows.append(f"| {mode} | {stage} | {cpu:.3f} | {duration:.3f} | "
                            f"{count} | {core:.2f}% | {total:.2f}% |")
            print(rows[-1], flush=True)
    rows.extend(["", "One sample per mode. A failed launch has no CPU reading.",
                 "", f"Executable SHA-256 `{EXE_SHA}`", ""])
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as summary:
        summary.write("\n".join(rows))
    if valid != len(MODES):
        raise SystemExit("Incomplete comparison. See the job summary.")


if __name__ == "__main__":
    main()
