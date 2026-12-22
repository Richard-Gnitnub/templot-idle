# Which part of Templot 564G used the CPU while idle?

**The WinEvent terminal reader accounted for almost all of Templot’s idle CPU time in the 564G GUI tests on Wine 9.0 and the local Bottles runner.** With a terminal the reader made no new reads and used no measurable processor time. Removing the two unused `Outline` references left the reader out of the executable.

In the second hosted Wine sample, the reader used **4.67 of 4.71 process CPU seconds**. All 295,097 completed calls to `ReadConsoleInput` failed with Windows error 6. The main thread spent 9.97 seconds waiting for messages.

[All 12 samples and call counters](564g-reader.csv) · [Previous comparison without reader counters](564g-outline.md) · [Martin’s follow-up on Templot Club](https://85a.uk/templot/club/index.php?threads/templot5-more-progress-discussions.1193/post-25834)

## What happened in the loop?

The [Free Pascal reader](https://gitlab.com/freepascal.org/fpc/source/-/blob/release_3_2_2/packages/rtl-console/src/win/winevent.pp#L115-175) waits on standard input. It continues to the console read without testing the wait result. When the read fails, the loop can return to the wait immediately. [Windows error 6](https://learn.microsoft.com/en-us/windows/win32/debug/system-error-codes--0-499-) means the handle is invalid for that operation.

* **Hosted Wine 9.0.** Standard input was null. Both calls failed with error 6. In the second sample all 295,097 waits and all 295,097 reads completed in under one millisecond.
* **Local Bottles.** Standard input was a character device. Every wait succeeded. All but 13 in the first sample and 36 in the second took less than one millisecond. The console read still failed with error 6 every time. A failed wait is therefore unnecessary for this behaviour.

In both Wine environments the main thread processed 50 timer messages in every sample. No idle callback requested an immediate repeat. The high CPU readings came from repeated failed console reads on another thread. We did not measure any timer internal to the terminal.

**Why might Lazarus differ?** [Windows allows a program to inherit standard input](https://learn.microsoft.com/en-us/windows/console/getstdhandle). To test the IDE observation, compare the same executable on the same machine inside and outside Lazarus. Record the input type, wait outcomes and reader CPU time. The current runs used a standalone launcher.

## Ten-second samples

### Ubuntu 24.04 with Wine 9.0

[Job 157529501550](https://github.com/Richard-Gnitnub/templot-idle/actions/runs/51023591769/job/157529501550) passed in 3 min 36 s on [`d1f4bd7`](https://github.com/Richard-Gnitnub/templot-idle/tree/d1f4bd795836d4641124511cc99f92a2f34e2875).

| Case | Process CPU s | Reader CPU s | Wait OK | Wait error 6 | Read OK | Read error 6 | Timer messages |
|---|---:|---:|---:|---:|---:|---:|---:|
| console-1 | 0.030 | 0.000 | 0 | 0 | 0 | 0 | 50 |
| gui-1 | 4.760 | 4.730 | 0 | 291,593 | 0 | 291,592 | 50 |
| trimmed-1 | 0.030 | — | — | — | — | — | 50 |
| trimmed-2 | 0.030 | — | — | — | — | — | 50 |
| gui-2 | 4.710 | 4.670 | 0 | 295,097 | 0 | 295,097 | 50 |
| console-2 | 0.030 | 0.000 | 0 | 0 | 0 | 0 | 50 |

### Local Bottles runner, Soda experimental 8.0

Separate local cross-check. Each launch used a fresh, offline Wine prefix and virtual desktop.

| Case | Process CPU s | Reader CPU s | Wait OK | Wait error 6 | Read OK | Read error 6 | Timer messages |
|---|---:|---:|---:|---:|---:|---:|---:|
| gui-1 | 5.280 | 5.240 | 395,526 | 0 | 0 | 395,526 | 50 |
| console-1 | 0.030 | 0.000 | 0 | 0 | 0 | 0 | 50 |
| trimmed-1 | 0.030 | — | — | — | — | — | 50 |
| trimmed-2 | 0.040 | — | — | — | — | — | 50 |
| console-2 | 0.040 | 0.000 | 0 | 0 | 0 | 0 | 50 |
| gui-2 | 5.220 | 5.180 | 320,189 | 0 | 0 | 320,189 | 50 |

## Run history

The [first Windows job](https://github.com/Richard-Gnitnub/templot-idle/actions/runs/51023591769/job/157529501824) stopped before launching Templot. The synthetic test still called the old mapping helper with one argument. The [test correction](https://github.com/Richard-Gnitnub/templot-idle/commit/426f82e97df1e63703a84d39aea8f0d1adc390e2) updated both calls and added four checks for reader snapshots. It changed no measurement code or binaries. **Native Windows reader measurements are pending.** The Windows results in the earlier report measured total and main thread CPU only.

The hosted jobs had a five-minute timeout each. Temporary staging was removed after download. No Templot files are stored here.

## How we measured it

We kept the trackpad active, waited two seconds, then compared two sets of counters about ten seconds apart. Each launch used a fresh folder. Each completed measurement job ran console, GUI and trimmed, then repeated them in reverse order. The runner checked the same active trackpad at both ends. Times are seconds. A zero CPU reading means the counter showed no increase.

* **console** and **gui** have the same 564G source, including both references to `Outline`. We rebuilt the [earlier instrumented pair](564g-idle-trace.md) with additional counters in a private copy of [Free Pascal 3.2.2 WinEvent](https://gitlab.com/freepascal.org/fpc/source/-/blob/release_3_2_2/packages/rtl-console/src/win/winevent.pp#L108-195). The project used Lazarus 4.2 in Default mode targeting Win64. The compiler option was `-WC` or `-WG`. Both builds kept the same checks for `System.IsConsole` around console-only startup actions.
* **trimmed** is the [previously tested GUI binary](564g-outline.md#how-the-builds-and-measurements-were-checked) without `Outline` in the two forms. It contains the same idle counters. The WinEvent reader is absent from this executable. Its reader fields are blank in the CSV and marked with a dash in the tables. No zero was inferred for an absent thread.
* The [observer generator](../observe_winevent.py) takes an exact 3.2.2 source file and writes a separate copy. The new unit was cross-compiled with `-Ur -O2`. The compiler saw that unit only inside the build sandbox. Its interface and indirect checksums matched the original. We verified the added method in both unstripped binaries and checked that stripping preserved the executable sections. The workflow [checks the archive, all three binaries and their subsystems](../builds.py) before launching them.
* The reader publishes its thread ID, standard input classification and aligned 64-bit counters. It calls the original wait and read functions in their original order, with the same arguments. On failure it collects [GetLastError](https://learn.microsoft.com/en-us/windows/win32/api/errhandlingapi/nf-errhandlingapi-getlasterror) before the next timing call. It never records keyboard data. The [probe](../probe.c) reads the counters twice. No per-call log is written. Counting and timing calls can affect the rate, so these are diagnostic measurements.
* For Windows the probe verifies the thread belongs to this process and adds the kernel and user time from [GetThreadTimes](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getthreadtimes). On Wine the [sampler](../reader.py) identifies the single thread named `T5WinEvent` under the Templot process and checks its identity at both ends. Linux process and thread tick totals come from [procfs](https://man7.org/linux/man-pages/man5/proc_pid_stat.5.html). Separate Wine services are outside the process total.
* The measurements describe steady idle time. They do not establish the effect on drawing speed, other Templot builds, the Lazarus IDE launch or every Windows configuration. The [earlier filename check](564g-outline.md#checks-on-disposable-wine-desktops) was a separate test under Wine.

## Reading the data

`process_cpu_s` includes the main and reader threads. Do not add those columns to it. Times are sampled independently and rounded, so the components may differ from the total by a few clock ticks. `machine_pct` is Templot’s share of all logical processors. `main_wait_s` and `callback_ms` are elapsed time spent in completed calls. The [idle trace](564g-idle-trace.md#reading-the-csv) explains the original counters.

`handle_class` is the value category of Free Pascal’s standard input at reader startup. 0 means null, 1 means the invalid-handle sentinel, 2 means any other value. `file_type` is the [Windows file type](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-getfiletype). `console_mode_ok` says whether [GetConsoleMode](https://learn.microsoft.com/en-us/windows/console/getconsolemode) succeeded.

`wait_enter` and `read_enter` count starts. The outcome columns count completions. `ok` counts a signalled wait or successful read. `invalid` counts failures with Windows error 6. `other_fail` counts other failures. `wait_unexpected` counts any other wait result. `last_err` is the most recent failure code as of the end of the sample. `under_ms` counts calls that returned in under one millisecond including error capture. A call can straddle a boundary, so the counts can differ by one. A zero delta does not tell us exactly where a sleeping thread stopped.

`worker_100ns` is the raw Windows thread time delta in 100 ns units, or -1 if unavailable. The Wine rows use the Linux task for `reader_cpu_s`. Thread IDs are local to a single run.
