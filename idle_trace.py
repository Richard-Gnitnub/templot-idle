"""Decode the 564G diagnostic builds' shared counters at the two sample edges."""

import re


FIELDS = (
    "signature console qpc_hz calls inactive disallowed done_false body changed backup "
    "lcl_idle final_false waits input_wakes handle_wakes timeouts failed wait_ticks quick "
    "wm_null paint timer mouse custom other poll_fail lamp callback_ticks menus infinite polls empty "
    "thread_100ns"
).split()


def decode(lines, label, wine):
    """Accept exactly one numeric record from the matching instrumented process."""
    if len(lines) != 1 or not re.fullmatch(rb"TRACE(?: [0-9]{1,19}){33}", lines[0]):
        raise ValueError("Missing, duplicate or malformed idle trace")
    data = dict(zip(FIELDS, map(int, lines[0].split()[1:]), strict=True))
    if (data["signature"] != 564001 or not data["qpc_hz"]
            or data["console"] != int(label.startswith("console-"))):
        raise ValueError("Idle trace header does not match the build")
    # The main thread can be partway through a callback or wait at either edge.
    wakes = sum(data[k] for k in ("input_wakes", "handle_wakes", "timeouts", "failed"))
    if (abs(wakes - data["waits"]) > 2 or data["quick"] > data["waits"] + 2
            or data["done_false"] > data["calls"] + 2
            or not any(data[k] for k in ("calls", "polls", "timer", "paint", "custom"))):
        raise ValueError("Inconsistent or empty idle trace")
    if wine:
        data["thread_100ns"] = None
    return data


def table(records):
    rows = ["", "### Idle diagnostics", "",
            "| Case | OnIdle calls | Done false | Waits | Under 1 ms | Wait s | Handler s | "
            "Main CPU s | Timer messages | Paint messages | Wait errors |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for label, d in records.items():
        hz = d["qpc_hz"]
        thread = (f'{d["leader_seconds"]:.3f}' if d["thread_100ns"] is None
                  else f'{d["thread_100ns"] / 1e7:.3f}')
        rows.append(f'| {label} | {d["calls"]} | {d["done_false"]} | {d["waits"]} | '
                    f'{d["quick"]} | {d["wait_ticks"] / hz:.3f} | {d["callback_ticks"] / hz:.3f} | '
                    f'{thread} | {d["timer"]} | {d["paint"]} | {d["failed"] + d["poll_fail"]} |')
    rows.extend(["", "Wait and handler times sum completed calls. A call can cross a sample "
                 "boundary. Main CPU refers to the Windows initial thread or Linux process leader. "
                 "See the job log for all numeric counters.", ""])
    return rows
