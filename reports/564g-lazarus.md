# Does a hidden console make Templot 564G quiet in Lazarus?

**The same 564G GUI executable ran quietly on native Windows when we supplied the NUL device as input.** It used about one logical processor when we offered the hidden console's input buffer instead. We got the same result with Lazarus F9 and with a direct launch. On Bottles the GUI was quiet with console input and busy with NUL.

We can now reproduce both behaviours on Windows without changing Templot. We still don't know which input Martin's copy receives. The test does not establish that his Lazarus setup redirects input to NUL.

[All 28 measurements](564g-lazarus.csv) · [Hidden-console job](https://github.com/Richard-Gnitnub/templot-idle/actions/runs/51062384665/job/157661764171) · [Windows console attachments](564g-hidden-input.csv) · [Earlier comparison removing Outline](564g-outline.md)

## Checking a running copy of Templot

[Run this PowerShell check twice](../README.md#check-your-own-windows-copy), once after F9 and once after double-clicking the same EXE. The earlier command reports the EXE fingerprint and idle CPU use. This one adds the immediate parent program, if known, and Templot's current standard input. A debugger or helper can be the immediate parent.

The [script](../Check-Templot.ps1) samples input before the five-second settling period and after the ten-second CPU measurement. The percentage covers the whole Templot process as a share of the machine. It cannot identify the busy thread. If matching builds show different input and CPU use, that gives us a specific difference to reproduce.

**What the check can miss.** Windows lets programs [replace standard handles and keep earlier copies](https://learn.microsoft.com/en-us/windows/console/getstdhandle#remarks). The two observations cannot establish exactly what Lazarus passed at startup or which handle the reader kept. Windows can also [restrict access to console handles across processes](https://learn.microsoft.com/en-us/windows/win32/api/handleapi/nf-handleapi-duplicatehandle#remarks). A console device name alone does not establish that the reader can use it. Treat unknown results as inconclusive.

The check uses the [internal layout of Windows process parameters](https://ntdoc.m417z.com/rtl_user_process_parameters), which [Microsoft says can change](https://learn.microsoft.com/en-us/windows/win32/api/winternl/ns-winternl-rtl_user_process_parameters). It checks the device name before reporting NUL because [several devices have the same file type](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-getfiletype).

### Windows verification

[One Windows job](https://github.com/Richard-Gnitnub/templot-idle/actions/runs/51068144719/job/157681499801) passed all 12 cases in 85 seconds under a five-minute limit. It ran [revision e6b614a](https://github.com/Richard-Gnitnub/templot-idle/tree/e6b614a122f62ae48977a75764704ad914f33ffe) on Windows Server 2022 build 20348 with 64-bit Windows PowerShell 5.1.20348.6016. No Templot files were involved.

| Known input | 64-bit program | 32-bit program |
|---|---|---|
| No handle | `NULL (no input handle)` | `NULL (no input handle)` |
| Windows NUL device | `NUL device` | `NUL device` |
| Invalid handle value | `INVALID_HANDLE_VALUE` | `INVALID_HANDLE_VALUE` |
| Disk file | `disk file` | `disk file` |
| Anonymous pipe | `pipe` | `pipe` |
| Console input buffer | `console device` | `console device` |

The [test programs](../test_input.cs) set and check their own input. The [test script](../test_input.ps1) ran the full timed check for no handle and NUL on both architectures. It called the same input detector directly for the other eight cases. These results verify the detector on this runner. They leave the behaviour on a particular Lazarus installation open.

## Native Windows with a hidden console

The important distinction is between **`NUL`**, an input device, and **a null handle**, meaning no input handle. In all four F9 runs the console window was hidden at launch and at both ends of the measurement. The test used Windows Server 2022 with four logical processors and Lazarus 4.2 without debugging.

* **Console input offered (`CONIN$`).** Templot's GUI build reported a null handle. The two F9 samples recorded 42,006,215 and 42,117,056 failed reads in about ten seconds each. The waits and reads failed with error 6, invalid handle. The reader accounted for all measured Templot CPU time, about 25% of the machine.
* **NUL device offered.** The same build reported a character device. GetConsoleMode failed, yet there were no completed waits, new reads or measurable CPU use during either F9 sample. The [reader counters](../probe.c) retain the last error separately. The last recorded read error was 1 even though no new reads occurred during sampling. We have no evidence that NUL provides working console input or that redirecting to it is a safe fix.
* **Direct controls.** Bypassing Lazarus produced the same split in the GUI build. Both direct GUI runs processed 51 timer messages. One recorded 42,032,541 failed reads and the other recorded none. The console build was quiet with either input.

At the checks, Windows listed neither Lazarus nor the Templot GUI build on the launcher's console. It listed the console build in both direct runs. [Microsoft documents that GUI programs start without a console attachment](https://learn.microsoft.com/en-us/windows/console/creation-of-a-console). The GUI build received no usable console input in either condition on this machine.

Each row is one ten-second sample. F9 cases were repeated in reverse order. CPU s is processor time used by Templot. The reader's CPU time is part of that total.

| Build and launch | Offered input | Templot input | Console mode | CPU s | Reader CPU s | Failed reads | Timer messages |
|---|---|---|---|---:|---:|---:|---:|
| GUI via F9 (1) | `CONIN$` | Null handle | Failed | 10.016 | 10.016 | 42,006,215 | 52 |
| GUI via F9 (1) | `NUL` | Character device | Failed | 0.000 | 0.000 | 0 | 50 |
| GUI via F9 (2) | `NUL` | Character device | Failed | 0.000 | 0.000 | 0 | 50 |
| GUI via F9 (2) | `CONIN$` | Null handle | Failed | 9.984 | 9.984 | 42,117,056 | 50 |
| GUI direct | `CONIN$` | Null handle | Failed | 10.016 | 10.016 | 42,032,541 | 51 |
| GUI direct | `NUL` | Character device | Failed | 0.000 | 0.000 | 0 | 51 |
| Console direct | `NUL` | Character device | Failed | 0.000 | 0.000 | 0 | 50 |
| Console direct | `CONIN$` | Console | Passed | 0.000 | 0.000 | 0 | 49 |

## How to read the hidden-console test

The launcher creates a console, hides its window and checks the standard input it passes to the next program. `CONIN$` is the console input buffer. `NUL` is a device which cannot supply console events. A null handle means the reader found no input handle. [Microsoft explains the different ways a process receives standard input](https://learn.microsoft.com/en-us/windows/console/getstdhandle#remarks).

In the F9 tests, that next program is Lazarus 4.2. Lazarus then starts the same 564G graphical executable without debugging. In the direct controls, the launcher passes the handles straight to Templot. We also run the console build directly to check how the same input choices behave with a program designed to use a console. Both builds display the trackpad.

The [Windows probe](../console_input.h) checks the launcher's console window at setup, immediately before F9 when applicable, and at both ends of each ten-second measurement. It records which processes [Windows lists on that console](https://learn.microsoft.com/en-us/windows/console/getconsoleprocesslist). The [counters inside Templot](../observe_winevent.py) independently record the standard input handle class, file type and result of GetConsoleMode. These checks distinguish the input offered by the launcher from the input the reader can use.

In the [attachment data](564g-hidden-input.csv), 1 means yes, 0 means no, −1 means unknown and blank means inapplicable. The `hidden_again` field records whether the probe had to hide the window again after GO. The probe checks visibility at specific points. Templot CPU time includes the reader and excludes Lazarus. Zero means no measurable increase during the sample.

## What made the difference on Bottles?

We kept the same 564G GUI build, Lazarus 4.2, F9 without debugging, working path and hidden console. We varied the standard input supplied to Lazarus. The [local test patch](lazarus-input.patch) checks that the IDE is attached to the console and records window visibility at F9 and when the child is found. The counters inside Templot record what its reader actually sees.

| Input to Lazarus | Templot console mode check | Templot CPU s | Reader CPU s | Failed reads | Timer messages |
|---|---|---:|---:|---:|---:|
| `CONIN$` (1) | Passed | 0.04 | 0.00 | 0 | 50 |
| `NUL` (1) | Failed | 5.15 | 5.12 | 384,034 | 50 |
| `NUL` (2) | Failed | 5.35 | 5.32 | 396,993 | 50 |
| `CONIN$` (2) | Passed | 0.03 | 0.00 | 0 | 50 |

With working console input the reader completed no waits and started no reads during either sample, consistent with waiting for an event. With `NUL` the wait returned successfully, the read failed with error 6 (invalid handle), and the reader kept trying. All four samples had 50 timer messages. OnIdle ran 75 times in each of the first three samples and 52 times in the last. None requested an immediate repeat.

The [Windows process code used by Lazarus 4.2](https://gitlab.com/freepascal.org/lazarus/lazarus/-/blob/lazarus_4_2/components/debuggerintf/fcl-proc331/win_process.inc#L225-244) passes an inheritance flag to CreateProcess. The [default is enabled](https://gitlab.com/freepascal.org/lazarus/lazarus/-/blob/lazarus_4_2/components/debuggerintf/fcl-proc331/processbody.inc#L404). That permits inheritance. It does not guarantee a console. We checked the type of input reaching Templot. The test does not identify the same individual handle across processes.

## What happened with an ordinary launch?

We started the test launcher without a console to pass on. Each row covers about ten seconds of idle trackpad time. CPU s is Templot's total processor time, including the reader. F9 means Run without debugging. F9 + FpDebug means the debugger was attached. GUI and Console both show the graphical trackpad. No console read succeeded in any sample.

On Windows Server 2022 all six ordinary GUI runs had a null input handle. The reader made 50.1–50.7 million failed reads per sample and accounted for all measured Templot CPU time to three decimal places. Templot used about one of four logical processors, or 25% of the machine. With the console build there were no new reads and no measurable increase in CPU time. Both the busy and quiet samples recorded 50 or 51 timer messages. No OnIdle call requested an immediate repeat or a backup.

### Windows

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

### Bottles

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

[Martin described a quiet run inside Lazarus without a visible terminal](https://85a.uk/templot/club/index.php?threads/templot5-more-progress-discussions.1193/post-25834). A hidden window alone tells us little about the input handle or whether the reader keeps retrying.

The [564G project files](https://85a.uk/templot/club/index.php?threads/564g-code-files.1602/) give us two things to check on the machine that shows the difference.

* In `OpenTemplot2026_564.lpi`, Default targets `TEMPLOT5_OUTPUT\templot_5.exe`. Debug and Release target `C:\85A\TEMPLOT555_OUTPUT\templot_5.exe` and set `GraphicApplication=True` (lines 31–109 and 687–718). Default omits that setting. [Lazarus defaults it to false](https://gitlab.com/freepascal.org/lazarus/lazarus/-/blob/lazarus_4_2/ide/packages/ideconfig/compileroptions.pp#L1435). All three modes set `RunWithoutDebug=True`. A build called Debug can therefore still run without a debugger.
* Pressing GO in this version asks Windows to minimise the console (`control_room.pas`, line 1809). This can leave console input available. We haven't established which files or input handles Martin had.

To check the same program both ways, run from Lazarus, open Task Manager's Details tab and use **Open file location** on `templot_5.exe`. Close Templot, then launch that exact file from the folder without rebuilding. Compare the same idle trackpad. Record the build mode, F9 or other Run command, debugger, Windows and Lazarus versions. Matching SHA-256 fingerprints check the file contents.

## How we checked

* We reused the [two instrumented Win64 builds](564g-reader.md) with both `Outline` imports. These use Free Pascal 3.2.2 and Lazarus 4.2 libraries. The builds differ by the console setting (`-WG` or `-WC`). Both guard console-only startup operations. We did not rebuild them in the IDE or run the 566d installer.
* In the ordinary launch comparison, the launcher detached from its own console. It then started either Templot or the real Windows `lazarus.exe` with default flags and handle inheritance disabled. For the hidden-console comparison, it allocated a new console and explicitly passed inheritable standard handles. Direct launch here means Win32 CreateProcess. We did not launch from Explorer, a command prompt, the Start Lazarus wrapper or a customised IDE profile.
* We used a fresh, minimal [launch project](../launch.py) with the prebuilt file as its target, compilation disabled and no input redirection. This isolates launching from building the full Templot project. [F9 selects the run path](https://gitlab.com/freepascal.org/lazarus/lazarus/-/blob/lazarus_4_2/ide/main.pp#L7561-7712) according to `RunWithoutDebug`. We tested both settings for the GUI and the supplied setting for the console control.
* The [probe](../lazarus.h) checked the IDE's child process and executable path. We checked the Lazarus run log, [whether Windows reported a debugger](https://learn.microsoft.com/en-us/windows/win32/api/debugapi/nf-debugapi-checkremotedebuggerpresent) and the file hash before and after. Each run started in a fresh directory at the same path on its platform. A second set of GUI runs reversed the order.
* The [Free Pascal runtime](https://gitlab.com/freepascal.org/fpc/source/-/blob/release_3_2_2/rtl/win/syswin.inc#L517-545) obtains standard input at startup. Our [counters](../observe_winevent.py) record the handle class, file type and [GetConsoleMode](https://learn.microsoft.com/en-us/windows/console/getconsolemode) result when the [WinEvent reader](https://gitlab.com/freepascal.org/fpc/source/-/blob/release_3_2_2/packages/rtl-console/src/win/winevent.pp#L108-176) starts. Handle class 0 means null, 1 means INVALID_HANDLE_VALUE and 2 means another handle. File type 2 alone does not establish usable console input.
* We allowed the active trackpad to settle for two seconds, then measured Templot alone for ten seconds, checking focus again at the end. CPU time excludes Lazarus and the Wine server. Windows used process and thread CPU counters. The local test used Linux process and named reader task ticks under Bottles' Soda experimental 8.0 runner with an isolated Wine prefix and Xvfb desktop. Zero means no measurable increase. A call can span a sample boundary.

## Reproducibility

The [hidden-console Windows job](https://github.com/Richard-Gnitnub/templot-idle/actions/runs/51062384665/job/157661764171) ran [the new probe](https://github.com/Richard-Gnitnub/templot-idle/commit/02ac9712424620f3366d155167dd825f9bef8699) in 2 minutes 25 seconds, including setup and checks. The [ordinary Windows job](https://github.com/Richard-Gnitnub/templot-idle/actions/runs/51059416701/job/157651550357) ran [the original probe](https://github.com/Richard-Gnitnub/templot-idle/commit/d307bc246074df77257cdbfde0da181201f92eac). For each job we removed the temporary draft and download secret after the runner verified the inputs. No Templot source or binaries are included in this repository.

| File | SHA-256 |
|---|---|
| [Lazarus 4.2 Win64 installer with FPC 3.2.2](https://www.lazarus-ide.org/index.php?page=checksums) | `5bb6b98a9fc4235262b7f424e2b03e9e81e09d9ef28c031c8463c645c897eec8` |
| Extracted lazarus.exe | `88b8e09601af80228f67b44261288711e80556fe1703e33585c88b66d3aabe59` |
| GUI test target | `81ea99d514158748543b6a7133fdddf9c43fa40a12e2ed3e5d885bccd421a65c` |
| Console control | `117877e2794e2b41d160e4112f8445b01352159bf64cd18015fe196433e3094b` |

## Repeating the hidden-console comparison

**Native Windows.** Select **Hidden-input-564G** and **Windows** in the workflow on this branch. The maintainer must first stage the verified private inputs. The [test order](../launch.py) is F9 with console input, NUL, NUL and console input. Four direct controls follow. The job runs only on request, with a five-minute limit.

**Earlier Bottles experiment.** The [original patch](lazarus-input.patch) applies to [the earlier probe at c217b0b](https://github.com/Richard-Gnitnub/templot-idle/tree/c217b0b85ef443388ccccc5556ee50178dd976d1). In a disposable checkout at that revision, apply `git apply reports/lazarus-input.patch` and rebuild the probe with the same GCC command as the workflow. Use a private Wine desktop, the minimal launch project, GUI target and IDE files. Run the probe in `ide` mode with the absolute target path, ten-second interval and absolute IDE path. Leave `USE_NUL_INPUT` unset for console input and set it to `1` for NUL. Each sample used a new Templot process, IDE process and profile.
