# Where did the idle CPU time go?

**On Windows, Templot’s idle handler spent less than three milliseconds in each 20-second sample.** The GUI-only process still used one full logical CPU. The main thread recorded no additional CPU time at the resolution of the Windows counter. That points to work on another thread.

In both GUI-only trials, Templot asked Lazarus to wait every time. The main thread spent about 19.91 seconds waiting. No wait returned in under a millisecond. The high CPU reading cannot be explained by the idle handler running continuously.

[All counters as CSV](564g-idle-trace.csv) · [GitHub Actions run](https://github.com/Richard-Gnitnub/templot-idle/actions/runs/50930503721) · [Original comparison](564g-baseline.md)

[Follow-up experiment with both unused imports removed](564g-outline.md)

## A lead in the Pascal libraries

The Free Pascal 3.2.2 compiler marked `Outline` as unused at `mint_unit.pas` line 45 and `file_viewer.pas` line 40. The compiler dependency listing and linked program show why those imports are worth testing.

1. [Outline](https://gitlab.com/freepascal.org/fpc/source/-/blob/release_3_2_2/packages/fv/src/outline.pas#L9) imports Free Vision’s `Drivers` unit.
2. [Drivers](https://gitlab.com/freepascal.org/fpc/source/-/blob/release_3_2_2/packages/fv/src/drivers.pas#L1605-1616) initialises system messages at startup. [SysMsg on Windows](https://gitlab.com/freepascal.org/fpc/source/-/blob/release_3_2_2/packages/fv/src/w32smsg.inc#L82-106) registers console event handlers.
3. [WinEvent](https://gitlab.com/freepascal.org/fpc/source/-/blob/release_3_2_2/packages/rtl-console/src/win/winevent.pp#L178-195) starts a background thread when the first handler registers. [Its loop](https://gitlab.com/freepascal.org/fpc/source/-/blob/release_3_2_2/packages/rtl-console/src/win/winevent.pp#L108-175) waits on standard input, then tries to read console events. It does not check whether the wait succeeded.

[A Windows GUI program can start without a standard input handle](https://learn.microsoft.com/en-us/windows/console/getstdhandle). If the wait and read both fail immediately, the thread can repeat without sleeping. This is a hypothesis. This run measured the process and its main thread. It did not measure that worker directly.

Keep console support while investigating. A useful controlled test would remove only the two unused imports from a disposable GUI build and check whether the background CPU time disappears.

## [Windows Server 2022](https://github.com/Richard-Gnitnub/templot-idle/actions/runs/50930503721/job/157221398847)

Job passed in 1 min 57 s.

| Trial | CPU seconds | Main CPU seconds | One logical CPU | Whole machine | OnIdle calls | Done false | Waits | Wait seconds | Handler seconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| console-1 | 0.000 | 0.000 | 0.00% | 0.00% | 99 | 0 | 99 | 20.036 | 0.0026 |
| gui-1 | 20.000 | 0.000 | 100.00% | 25.00% | 98 | 0 | 98 | 19.909 | 0.0025 |
| gui-2 | 20.000 | 0.000 | 100.00% | 25.00% | 100 | 0 | 100 | 19.910 | 0.0026 |
| console-2 | 0.000 | 0.000 | 0.00% | 0.00% | 97 | 0 | 97 | 19.857 | 0.0026 |

| Trial | Waits under 1 ms | Input wakes | Wait errors | Timer messages | Paint messages | Menu redraws | Data changes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| console-1 | 0 | 99 | 0 | 99 | 4 | 0 | 0 |
| gui-1 | 0 | 98 | 0 | 99 | 4 | 0 | 0 |
| gui-2 | 0 | 100 | 0 | 100 | 4 | 0 | 0 |
| console-2 | 0 | 97 | 0 | 97 | 4 | 0 | 0 |

## [Ubuntu 24.04 and Wine](https://github.com/Richard-Gnitnub/templot-idle/actions/runs/50930503721/job/157221399086)

**Not measured.** Package downloads exceeded the five-minute job limit. GitHub cancelled setup before Templot started and reported 5 min 15 s including cancellation and cleanup. The Linux figures in the [baseline](564g-baseline.md) belong to the earlier run.

## How the test works

The [baseline](564g-baseline.md) used two Win64 builds from the same [564G source archive](https://85a.uk/templot/club/index.php?threads/564g-code-files.1602/). For this run, both builds gained the same in-memory counters in Templot and the Lazarus 4.2 libraries. Free Pascal 3.2.2 built both in Default mode. Only the console option changed between them. Both opened the graphical trackpad. The test used clean folders and default launch flags.

The probe checked the active trackpad, let it settle for two seconds, then took two counter readings 20 seconds apart. It checked focus again at the end. The order was console, GUI, GUI, console. Each hosted job had a five-minute limit. Neither build wrote a log entry per callback.

**CPU seconds** measure work done by the Templot process. **Main CPU seconds** cover the initial Windows thread or the Linux process leader. Separate Wine helper processes are excluded. **Wait seconds** and **handler seconds** measure elapsed time, including time spent asleep. A call that overlaps a boundary counts when it finishes, so completed waits can add up to slightly more than 20 seconds. A zero CPU reading means the counter registered no increase.

## Reading the [CSV](564g-idle-trace.csv)

| Fields | Meaning |
| --- | --- |
| `signature`, `console`, `qpc_hz` | Counter layout identifier, console support flag and clock ticks per second. |
| `calls`, `inactive`, `disallowed`, `done_false` | Templot idle calls, inactive callbacks, times the idle preference flag was false and requests for another immediate pass. |
| `body`, `changed`, `backup` | Calls past startup checks, calls seeing changed data and requests to save a backup. |
| `lcl_idle`, `final_false` | Lazarus idle entries and decisions to continue after all idle handlers. |
| `waits`, `quick`, `infinite` | Completed message waits, waits shorter than 1 ms and waits with no timeout set. |
| `input_wakes`, `handle_wakes`, `timeouts`, `failed` | Wait results for message queue activity, signalled handles, timeouts and other results. |
| `wait_ticks`, `callback_ticks` | Elapsed ticks inside the Windows wait function and inside Templot’s idle handler. Divide by `qpc_hz` for seconds. |
| `wm_null`, `paint`, `timer`, `mouse`, `custom`, `other` | Windows messages removed from the queue, grouped by message number. Custom covers 0x400 through 0xFFFF. |
| `polls`, `poll_fail`, `empty` | Zero-time queue checks, failed checks and queue signals followed by no removable message. |
| `lamp`, `menus` | Red-lamp timer calls and menu bars queued for redraw. |

[Workflow and build fingerprints](https://github.com/Richard-Gnitnub/templot-idle/tree/dc2d2068185cdb72fd799cc6624bc732f39702f3) · [Counter reader](../probe.c) · [Checks and units](../idle_trace.py)
