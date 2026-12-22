"""Decode the 564G WinEvent probe and sample its named Linux task under Wine."""

from pathlib import Path
import re
import time


PROC = Path("/proc")
FIELDS = (
    "signature tid handle_class file_type console_mode_ok "
    "wait_enter wait_ok wait_invalid wait_other_fail wait_unexpected "
    "read_enter read_ok read_invalid read_other_fail wait_last_err read_last_err "
    "wait_under_ms read_under_ms worker_100ns"
).split()


def decode(lines):
    """Headers and last errors are values. A worker time of -1 means unavailable."""
    if (len(lines) != 1 or not isinstance(lines[0], bytes)
            or not re.fullmatch(rb"READER(?: [0-9]{1,20}){18} (?:-1|[0-9]{1,20})", lines[0])):
        raise ValueError("Missing, duplicate or malformed reader trace")
    d = dict(zip(FIELDS, map(int, lines[0].split()[1:]), strict=True))
    if (d["signature"] != 564002 or not d["tid"] or d["handle_class"] > 2
            or d["console_mode_ok"] > 1 or max(d.values()) >= 2**64
            or any(d[k] >= 2**32 for k in ("tid", "file_type", "wait_last_err", "read_last_err"))):
        raise ValueError("Invalid reader trace header or field range")
    # A call may span a sample edge. A worker blocked throughout can have all zeros.
    waits = d["wait_ok"] + d["wait_invalid"] + d["wait_other_fail"] + d["wait_unexpected"]
    reads = d["read_ok"] + d["read_invalid"] + d["read_other_fail"]
    if (abs(waits - d["wait_enter"]) > 2 or abs(reads - d["read_enter"]) > 2
            or abs(waits - d["read_enter"]) > 2
            or d["wait_under_ms"] > waits + 2 or d["read_under_ms"] > reads + 2):
        raise ValueError("Inconsistent reader counters")
    return d


def _stat(path):
    # Read name and counters together. A task name can include spaces or ')'.
    name, _, rest = path.read_bytes().rpartition(b") ")
    fields = rest.split()  # Starts at field 3. utime, stime and starttime are 14, 15 and 22.
    if len(fields) < 20:
        raise ValueError("Incomplete Linux task statistics")
    return name.partition(b" (")[2], int(fields[19]), int(fields[11]) + int(fields[12])


def sample_linux(point):
    """Return Linux TID, task start, CPU ticks and sample time for one T5WinEvent."""
    if not point:
        return None
    pid, start = point[:2]
    process = PROC / pid
    found = []
    try:
        for stat in (process / "task").glob("[0-9]*/stat"):
            try:
                name, born, ticks = _stat(stat)
            except (FileNotFoundError, ProcessLookupError):
                continue  # An unrelated task may exit during enumeration.
            if name == b"T5WinEvent" and stat.parent.name != pid:
                found.append((stat.parent.name, born, ticks, time.monotonic()))
        if _stat(process / "stat")[1] != start:
            raise ValueError("Linux Templot process changed")
    except OSError as exc:
        raise ValueError("Cannot read Linux Templot tasks") from exc
    if len(found) != 1:
        raise ValueError("Missing or ambiguous T5WinEvent task")
    return found[0]


def table(traces):
    """The trimmed control does not contain this worker."""
    samples = [(label, d["reader"]) for label, d in traces.items() if "reader" in d]
    if not samples:
        return []
    rows = ["", "### WinEvent input reader", "",
            "Counts refer to completed calls. Error 6 means an invalid handle. "
            "The job log includes every outcome and the counts below one millisecond.", "",
            "| Case | Reader CPU s | Wait OK | Wait error 6 | Read OK | Read error 6 |",
            "|---|---:|---:|---:|---:|---:|"]
    for name, d in samples:
        rows.append(f'| {name} | {d["cpu_seconds"]:.4f} | {d["wait_ok"]} | '
                    f'{d["wait_invalid"]} | {d["read_ok"]} | {d["read_invalid"]} |')
    return rows + [""]
