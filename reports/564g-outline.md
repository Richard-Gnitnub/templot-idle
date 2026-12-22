# Templot 564G idle CPU after removing two unused imports

**Removing both `Outline` imports brought the graphical build’s idle CPU use down to about the level of the console build on Windows and Wine.** All 12 launches reached the active trackpad and passed the focus and counter checks.

| System | Original GUI | GUI without Outline | Console control |
| --- | ---: | ---: | ---: |
| Windows Server 2022 | 100.00–100.01% | 0.00% | 0.00–0.16% |
| Ubuntu 24.04 with Wine 9.0 | 45.93–45.94% | 0.30–0.40% | 0.30% |

Each cell shows two readings or their range as a percentage of **one logical CPU**. Both runners had four logical CPUs. On Windows, one busy logical CPU occupied about a quarter of the machine. A zero means the counter saw no increase over ten seconds.

[All 12 measurements and counters](564g-outline.csv) · [GitHub Actions run, 22 December 2026](https://github.com/Richard-Gnitnub/templot-idle/actions/runs/51000018252) · [Original comparison](564g-baseline.md)

## What explains the drop?

The original graphical build used about 10 CPU seconds per sample on Windows and 4.6 on Wine. In both cases the main thread spent about 9.96 seconds waiting for messages. Templot’s `Application.OnIdle` never requested another immediate pass. Timer and paint messages continued after the change.

Loading `Outline` also loads Free Vision, which starts a background thread to read console events. A graphical program can start without a console. If the thread’s wait and read both fail immediately, it can keep trying without sleeping. The thread’s code is present in the original executable and absent in the changed build.

The comparison isolates the extra CPU use to loading those dependencies in this 564G build. The reader is the likely cause. We measured the process and its main thread, without recording the reader’s individual calls.

**Recommendation.** Keep the current console option while checking the change against the intended release. Only the graphical build had the imports removed. This trial did not rebuild 566d or test a console build without the imports. The filename issue below needs separate attention.

## What changes for someone using Templot?

`Outline` supplies a text-mode tree viewer. Neither Quick Set nor the BOX file viewer calls it. Removing those imports changes the code that runs when the program starts. The edit changes no turnout calculations, drawing routines or BOX format definitions. We did not compare generated track geometry or saved layouts.

The graphical build without the imports no longer includes Free Vision’s [console input thread](https://gitlab.com/freepascal.org/fpc/source/-/blob/release_3_2_2/packages/rtl-console/src/win/winevent.pp#L108-195) or its [console close, logoff and shutdown handler](https://gitlab.com/freepascal.org/fpc/source/-/blob/release_3_2_2/packages/fv/src/w32smsg.inc#L62-106). Both graphical builds still open the trackpad. We tested normal exit. We did not test a forced shutdown or logoff.

### Checks on disposable Wine desktops

These checks used the same two graphical executables as the hosted jobs. Each ran in a fresh, offline Wine prefix using the Bottles Soda 8.0 experimental runner. The viewer opened on an empty BOX folder. No modeller’s work was involved.

| Check | Original GUI | GUI without Outline |
| --- | --- | --- |
| Open Quick Set, change the hand to right, return to the trackpad | PASS | PASS |
| Open the BOX file viewer, toggle “images clickable”, return to the trackpad | PASS | PASS |
| Repeat both checks in a folder called `TEMPLOT_Café` | PASS | PASS |
| Click Smooth QUIT once in `TEMPLOT_DEV` | PASS, exit code 0 after 8.222 s | PASS, exit code 0 after 8.224 s |
| Click Smooth QUIT once in `TEMPLOT_Café` | PASS, exit code 0 after 8.189 s | PASS, exit code 0 after 8.195 s |
| Copy a synthetic backup in `TEMPLOT_DEV` | PASS, identical bytes | PASS, identical bytes |
| Copy the same backup in `TEMPLOT_Café` | FAIL, missing copy | FAIL, missing copy |

The first exit check stopped after five seconds. Allowing longer showed that both programs exited cleanly. The timings show when the processes exited, with no claim of a speed difference.

**One real difference concerns filenames.** Free Vision’s [startup routine](https://gitlab.com/freepascal.org/fpc/source/-/blob/release_3_2_2/packages/fv/src/drivers.pas#L1605-1619) switches some older Windows file functions to the [OEM code page](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-setfileapistooem) for the running process. Without that call, those functions use the default ANSI code page. Both builds still use `CopyFileA`. Wine’s file trace showed that the original read the é as U+251C U+2310 and the changed build read it as U+00C3 U+00A9. Both looked in the wrong folder. The failure predates this change. The different interpretation could matter on other systems.

The 564G development build clears previous backups at startup. To isolate the copy in the original `control_room.pas` lines 2269–2273, the test placed a marker in `ebk1.ebk` after that cleanup, while the printer notice was open. It checked whether Templot created an identical `pb.ebk`. This tested only the copy step. Full recovery, BOX loading and saving, and native Windows filename handling remain untested.

## How the builds and measurements were checked

We used the [564G source](https://85a.uk/templot/club/index.php?threads/564g-code-files.1602/) from 11 August 2026. The [previous investigation](564g-idle-trace.md) describes the dependency chain and the counters. The console and GUI controls here are the same instrumented executables used in that run. Both guard console-only startup actions with `System.IsConsole`.

For the third build, we removed only `Outline` from the interface uses lists in `mint_unit.pas` line 45 and `file_viewer.pas` line 40. The compiler flagged both as unused. We checked the 162 project inputs, the compiler options, the counter code and the Lazarus changes against the GUI control. Only those two lines changed. All three builds use Free Pascal 3.2.2, Lazarus 4.2, Default mode and Win64. The source archive has SHA-256 `751a1a07c408375765e84aa99dcbd7967df76559feb07ebad000fc6ca0c1d585`.

The [workflow](https://github.com/Richard-Gnitnub/templot-idle/blob/7daab710d13994f07141d0b7cb2621f68737f7a4/.github/workflows/idle.yml) verifies [the archive and all three executables](https://github.com/Richard-Gnitnub/templot-idle/blob/7daab710d13994f07141d0b7cb2621f68737f7a4/builds.py) against pinned SHA-256 values. A new run needs fresh staging. We removed the temporary download secret and unpublished draft after both runners verified their copies.

Each launch used a clean folder, default flags and an active trackpad. After a two-second settling period, the probe measured ten seconds of idle time, then checked focus again. The trial names below identify the console control (`console`, -WC), original graphical control (`gui`, -WG) and graphical build without Outline (`trimmed`, -WG). Each job ran those three in order, then repeated them in reverse. Each job had a five-minute limit.

CPU percentages are relative to one logical processor unless labelled “whole machine”. Main CPU seconds cover the initial Windows thread or the Linux process leader. The Linux process total excludes separate Wine helpers. On Wine the two counters are read separately. In `console-2` the leader reading exceeded the process reading by 0.01 s, so differences that small cannot resolve individual thread activity. Waits and handler times count calls as they finish, so some can cross the sample boundary. See the [counter definitions](564g-idle-trace.md#reading-the-csv).

## [Windows Server 2022](https://github.com/Richard-Gnitnub/templot-idle/actions/runs/51000018252/job/157450609162)

Job passed in 1 min 46 s.

| Trial | CPU seconds | Main CPU seconds | One logical CPU | Whole machine | OnIdle calls | Done false | Waits | Wait seconds | Handler seconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| console-1 | 0.016 | 0.016 | 0.16% | 0.04% | 49 | 0 | 49 | 10.091 | 0.0014 |
| gui-1 | 10.016 | 0.000 | 100.01% | 25.00% | 51 | 0 | 51 | 9.957 | 0.0014 |
| trimmed-1 | 0.000 | 0.000 | 0.00% | 0.00% | 48 | 0 | 48 | 9.887 | 0.0013 |
| trimmed-2 | 0.000 | 0.000 | 0.00% | 0.00% | 50 | 0 | 50 | 9.828 | 0.0014 |
| gui-2 | 10.016 | 0.000 | 100.00% | 25.00% | 49 | 0 | 49 | 9.959 | 0.0014 |
| console-2 | 0.000 | 0.000 | 0.00% | 0.00% | 51 | 0 | 51 | 10.060 | 0.0014 |

| Trial | Waits under 1 ms | Input wakes | Wait errors | Timer messages | Paint messages | Menu redraws | Data changes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| console-1 | 0 | 49 | 0 | 50 | 4 | 0 | 0 |
| gui-1 | 0 | 51 | 0 | 51 | 4 | 0 | 0 |
| trimmed-1 | 0 | 48 | 0 | 49 | 4 | 0 | 0 |
| trimmed-2 | 0 | 50 | 0 | 50 | 4 | 0 | 0 |
| gui-2 | 0 | 49 | 0 | 50 | 4 | 0 | 0 |
| console-2 | 0 | 51 | 0 | 51 | 4 | 0 | 0 |

## [Ubuntu 24.04 with Wine 9.0](https://github.com/Richard-Gnitnub/templot-idle/actions/runs/51000018252/job/157450608679)

Job passed in 3 min 32 s.

| Trial | CPU seconds | Main CPU seconds | One logical CPU | Whole machine | OnIdle calls | Done false | Waits | Wait seconds | Handler seconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| console-1 | 0.030 | 0.030 | 0.30% | 0.08% | 75 | 0 | 75 | 9.958 | 0.0022 |
| gui-1 | 4.600 | 0.030 | 45.93% | 11.48% | 75 | 0 | 75 | 9.960 | 0.0022 |
| trimmed-1 | 0.040 | 0.040 | 0.40% | 0.10% | 75 | 0 | 75 | 9.960 | 0.0020 |
| trimmed-2 | 0.030 | 0.030 | 0.30% | 0.07% | 75 | 0 | 75 | 9.955 | 0.0021 |
| gui-2 | 4.600 | 0.040 | 45.94% | 11.49% | 75 | 0 | 75 | 9.957 | 0.0021 |
| console-2 | 0.030 | 0.040 | 0.30% | 0.07% | 75 | 0 | 75 | 9.956 | 0.0021 |

| Trial | Waits under 1 ms | Input wakes | Wait errors | Timer messages | Paint messages | Menu redraws | Data changes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| console-1 | 0 | 75 | 0 | 50 | 4 | 0 | 0 |
| gui-1 | 0 | 75 | 0 | 50 | 4 | 0 | 0 |
| trimmed-1 | 0 | 75 | 0 | 50 | 4 | 0 | 0 |
| trimmed-2 | 0 | 75 | 0 | 50 | 4 | 0 | 0 |
| gui-2 | 0 | 75 | 0 | 50 | 4 | 0 | 0 |
| console-2 | 0 | 75 | 0 | 50 | 4 | 0 | 0 |
