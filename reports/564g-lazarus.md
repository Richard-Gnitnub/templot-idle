# Why can Templot 564G run quietly in Lazarus with no visible terminal?

**We reproduced a quiet run on Bottles by giving Lazarus working console input.** The same Templot GUI executable was busy when we supplied a different input device. The console window was hidden at launch in both cases. Ordinary F9 on Windows Server 2022 did not reproduce the quiet run. We still need to establish what input is available on the PC where the difference was first seen.

[All 20 samples and counters](564g-lazarus.csv) · [Windows job](https://github.com/Richard-Gnitnub/templot-idle/actions/runs/51059416701/job/157651550357) · [Earlier comparison removing Outline](564g-outline.md)

## What made the difference on Bottles?

We kept the same 564G GUI build, Lazarus 4.2, F9 without debugging, working path and hidden console. We varied the standard input supplied to Lazarus. The [local test patch](lazarus-input.patch) checks that the IDE is attached to the console and records window visibility at F9 and when the child is found. The counters inside Templot record what its reader actually sees.

| Input to Lazarus | Templot console mode check | Templot CPU s | Reader CPU s | Failed reads | Timer messages |
|---|---|---:|---:|---:|---:|
| `CONIN$` (1) | Passed | 0.04 | 0.00 | 0 | 50 |
| `NUL` (1) | Failed | 5.15 | 5.12 | 384,034 | 50 |
| `NUL` (2) | Failed | 5.35 | 5.32 | 396,993 | 50 |
| `CONIN$` (2) | Passed | 0.03 | 0.00 | 0 | 50 |

`CONIN$` is the console input buffer. `NUL` is a device that cannot supply console events. It differs from a null handle, which means no input handle was supplied. [Microsoft describes how a program can receive or redirect standard input](https://learn.microsoft.com/en-us/windows/console/getstdhandle#remarks).

With working console input the reader completed no waits and started no reads during either sample, consistent with waiting for an event. With `NUL` the wait returned successfully, the read failed with error 6 (invalid handle), and the reader kept trying. All four samples had 50 timer messages. OnIdle ran 75 times in each of the first three samples and 52 times in the last. None requested an immediate repeat.

The [Windows process code used by Lazarus 4.2](https://gitlab.com/freepascal.org/lazarus/lazarus/-/blob/lazarus_4_2/components/debuggerintf/fcl-proc331/win_process.inc#L225-244) passes an inheritance flag to CreateProcess. The [default is enabled](https://gitlab.com/freepascal.org/lazarus/lazarus/-/blob/lazarus_4_2/components/debuggerintf/fcl-proc331/processbody.inc#L404). That permits inheritance. It does not guarantee a console. We checked the type of input reaching Templot, not the identity of the handle across processes. **The explicit hidden-console experiment ran only on Bottles.**

## What happened with an ordinary launch?

We started the test launcher without a console to pass on. Each row covers about ten seconds of idle trackpad time. CPU s is Templot's total processor time, including the reader. F9 means Run without debugging. F9 + FpDebug means the debugger was attached. GUI and Console both show the graphical trackpad. No console read succeeded in any sample.

On Windows Server 2022 all six GUI runs had a null input handle. The reader made 50.1–50.7 million failed reads per sample and accounted for all measured Templot CPU time to three decimal places. Templot used about one of four logical processors, or 25% of the machine. With the console build there were no new reads and no measurable increase in CPU time. Both the busy and quiet samples recorded 50 or 51 timer messages. No OnIdle call requested an immediate repeat or a backup.

## Windows

| Build | Launch | Input | CPU s | Reader CPU s | Wait OK | Wait error 6 | Read error 6 |
|---|---|---|---:|---:|---:|---:|---:|
| GUI | Direct (1) | Null | 10.000 | 10.000 | 0 | 50,202,177 | 50,202,178 |
| GUI | F9 (1) | Null | 10.016 | 10.016 | 0 | 50,703,831 | 50,703,830 |
| GUI | F9 + FpDebug (1) | Null | 10.016 | 10.016 | 0 | 50,570,233 | 50,570,232 |
| Console | Direct | Console | 0.000 | 0.000 | 0 | 0 | 0 |
| Console | F9 | Console | 0.000 | 0.000 | 0 | 0 | 0 |
| GUI | F9 + FpDebug (2) | Null | 10.000 | 10.000 | 0 | 50,654,811 | 50,654,810 |
| GUI | F9 (2) | Null | 10.016 | 10.016 | 0 | 50,123,213 | 50,123,212 |
| GUI | Direct (2) | Null | 10.016 | 10.016 | 0 | 50,590,425 | 50,590,424 |

## Bottles

| Build | Launch | Input | CPU s | Reader CPU s | Wait OK | Wait error 6 | Read error 6 |
|---|---|---|---:|---:|---:|---:|---:|
| GUI | Direct (1) | Character device | 5.280 | 5.250 | 411,214 | 0 | 411,214 |
| GUI | F9 (1) | Character device | 5.280 | 5.250 | 399,184 | 0 | 399,184 |
| GUI | F9 + FpDebug (1) | Null | 5.860 | 5.820 | 0 | 321,790 | 321,790 |
| Console | Direct | Console | 0.040 | 0.000 | 0 | 0 | 0 |
| Console | F9 | Console | 0.040 | 0.000 | 0 | 0 | 0 |
| GUI | F9 + FpDebug (2) | Null | 6.000 | 5.960 | 0 | 295,263 | 295,263 |
| GUI | F9 (2) | Character device | 5.340 | 5.320 | 362,571 | 0 | 362,570 |
| GUI | Direct (2) | Character device | 5.570 | 5.530 | 348,282 | 0 | 348,282 |

On Bottles, the ordinary direct and F9 GUI runs received a character device on which GetConsoleMode failed. The waits succeeded but the reads failed. With FpDebug attached, Templot received a null handle. Both calls failed and the reader still used most of Templot's CPU time. We did not identify the character device in the ordinary runs.

## Why a window can be misleading

[Martin described a quiet run inside Lazarus without a visible terminal](https://85a.uk/templot/club/index.php?threads/templot5-more-progress-discussions.1193/post-25834). The useful distinction is whether the reader has working console input. A window's visibility alone cannot tell us that.

The [564G project files](https://85a.uk/templot/club/index.php?threads/564g-code-files.1602/) give us two things to check on the machine that shows the difference.

* In `OpenTemplot2026_564.lpi`, Default targets `TEMPLOT5_OUTPUT\templot_5.exe`. Debug and Release target `C:\85A\TEMPLOT555_OUTPUT\templot_5.exe` and set `GraphicApplication=True` (lines 31–109 and 687–718). Default omits that setting. [Lazarus defaults it to false](https://gitlab.com/freepascal.org/lazarus/lazarus/-/blob/lazarus_4_2/ide/packages/ideconfig/compileroptions.pp#L1435). All three modes set `RunWithoutDebug=True`. A build called Debug can therefore still run without a debugger.
* Pressing GO in this version asks Windows to minimise the console (`control_room.pas`, line 1809). This can leave console input available. We haven't established which files or input handles Martin had.

To check the same program both ways, run from Lazarus, open Task Manager's Details tab and use **Open file location** on `templot_5.exe`. Close Templot, then launch that exact file from the folder without rebuilding. Compare the same idle trackpad. Record the build mode, F9 or other Run command, debugger, Windows and Lazarus versions. Matching SHA-256 fingerprints check the file contents.

## How we checked

* We reused the [two instrumented Win64 builds](564g-reader.md) with both `Outline` imports. These use Free Pascal 3.2.2 and Lazarus 4.2 libraries. The builds differ by the console setting (`-WG` or `-WC`). Both guard console-only startup operations. We did not rebuild them in the IDE or run the 566d installer.
* The launcher detached from its own console. It started the target directly with default flags and handle inheritance disabled, or started the real Windows `lazarus.exe` the same way. Direct launch here means Win32 CreateProcess. We did not test Explorer, a terminal, the Start Lazarus wrapper or a customised IDE profile.
* We used a fresh, minimal [launch project](../launch.py) with the prebuilt file as its target, compilation disabled and no input redirection. This isolates launching from building the full Templot project. [F9 selects the run path](https://gitlab.com/freepascal.org/lazarus/lazarus/-/blob/lazarus_4_2/ide/main.pp#L7561-7712) according to `RunWithoutDebug`. We tested both settings for the GUI and the supplied setting for the console control.
* The [probe](../lazarus.h) checked the IDE's child process and executable path. We checked the Lazarus run log, [whether Windows reported a debugger](https://learn.microsoft.com/en-us/windows/win32/api/debugapi/nf-debugapi-checkremotedebuggerpresent) and the file hash before and after. Each run started in a fresh directory at the same path on its platform. A second set of GUI runs reversed the order.
* The [Free Pascal runtime](https://gitlab.com/freepascal.org/fpc/source/-/blob/release_3_2_2/rtl/win/syswin.inc#L517-545) obtains standard input at startup. Our [counters](../observe_winevent.py) record the handle class, file type and [GetConsoleMode](https://learn.microsoft.com/en-us/windows/console/getconsolemode) result when the [WinEvent reader](https://gitlab.com/freepascal.org/fpc/source/-/blob/release_3_2_2/packages/rtl-console/src/win/winevent.pp#L108-176) starts. Handle class 0 means null, 1 means INVALID_HANDLE_VALUE and 2 means another handle. File type 2 alone does not establish usable console input.
* We allowed the active trackpad to settle for two seconds, then measured Templot alone for ten seconds, checking focus again at the end. CPU time excludes Lazarus and the Wine server. Windows used process and thread CPU counters. The local test used Linux process and named reader task ticks under Bottles' Soda experimental 8.0 runner with an isolated Wine prefix and Xvfb desktop. Zero means no measurable increase. A call can span a sample boundary.

## Reproducibility

The [Windows job](https://github.com/Richard-Gnitnub/templot-idle/actions/runs/51059416701/job/157651550357) ran [this test revision](https://github.com/Richard-Gnitnub/templot-idle/commit/d307bc246074df77257cdbfde0da181201f92eac). The temporary draft and download secret were removed after the runner verified the inputs. No Templot source or binaries are included in this repository.

| File | SHA-256 |
|---|---|
| [Lazarus 4.2 Win64 installer with FPC 3.2.2](https://www.lazarus-ide.org/index.php?page=checksums) | `5bb6b98a9fc4235262b7f424e2b03e9e81e09d9ef28c031c8463c645c897eec8` |
| Extracted lazarus.exe | `88b8e09601af80228f67b44261288711e80556fe1703e33585c88b66d3aabe59` |
| GUI test target | `81ea99d514158748543b6a7133fdddf9c43fa40a12e2ed3e5d885bccd421a65c` |
| Console control | `117877e2794e2b41d160e4112f8445b01352159bf64cd18015fe196433e3094b` |

## Repeating the additional input comparison

In a disposable checkout at the tested revision with the report patch available, apply `git apply reports/lazarus-input.patch` and rebuild the probe with the same GCC command as the workflow. Use a private Wine desktop and the same minimal launch project, GUI target and IDE files. Run the probe in `ide` mode with the absolute target path, ten-second interval and absolute IDE path. Leave `USE_NUL_INPUT` unset for the console input case and set it to `1` for the NUL device. The order was console input, NUL, NUL, console input. Each sample used a new Templot process, IDE process and profile.

The patch allocates and hides the launcher console, verifies console input, passes inheritable handles to Lazarus and keeps output and error on the same console. The test sets an environment flag to select the input device. The patch applies to the measuring program. It does not change Templot, Lazarus or the hosted job.
