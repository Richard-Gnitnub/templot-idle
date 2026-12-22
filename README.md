# Templot idle CPU

Does Templot use more CPU at idle without a console? The 564G tests compare programs compiled from source. The two 566d tests use the existing installer. GitHub-hosted machines run the measurements. You can leave your own Templot closed.

[Martin’s question on Templot Club](https://85a.uk/templot/club/index.php?threads/model-context-protocol-mcp-some-help-from-ai.1697/post-25828) prompted this experiment.

## Reports

**The hidden-console test gave opposite results on Windows and Bottles.** On Windows Server 2022, the same 564G GUI executable was quiet when supplied with the NUL device. Offering console input left the reader with a null handle and about 42 million failed reads in ten seconds. This happened both through Lazarus F9 and directly.

* [564G Lazarus comparison](reports/564g-lazarus.md) · [Individual measurements](reports/564g-lazarus.csv)

The WinEvent terminal reader accounted for almost all of Templot’s idle CPU time in the 564G GUI tests on Windows Server 2022, Wine 9.0 and the local Bottles runner.

* [564G terminal reader results](reports/564g-reader.md) · [Individual wait and read outcomes](reports/564g-reader.csv)

**The two unused `Outline` imports made a measurable difference in 564G.** Removing them from the graphical build cut idle use from one full logical CPU to 0.00% measured on Windows, and from about 46% to 0.3–0.4% on Wine. Both builds had trouble copying a backup in a folder with an accented name.

* [564G results and behaviour checks](reports/564g-outline.md) · [All 12 measurements](reports/564g-outline.csv)
* [564G idle handler investigation](reports/564g-idle-trace.md) · [Windows counters](reports/564g-idle-trace.csv)
* [564G console comparison](reports/564g-baseline.md) · [Eight original measurements](reports/564g-baseline.csv)

## Check your own Windows copy

Does Templot have different standard input after F9 in Lazarus and after a double-click in Windows?

1. Press **F9** in Lazarus. Click **GO** and leave one Templot trackpad open.
2. Open [the PowerShell check as plain text](https://raw.githubusercontent.com/Richard-Gnitnub/templot-idle/e6b614a122f62ae48977a75764704ad914f33ffe/Check-Templot.ps1). Read it, then press **Ctrl+A**, **Ctrl+C**.
3. Open **Windows PowerShell** (64-bit, without administrator rights). Paste the whole block and press **Enter**. When prompted, switch back to the trackpad and leave it alone for **15 seconds**.
4. Label the six result lines **F9**. Close Templot. Double-click the **same** `templot_5.exe` without rebuilding it. Click **GO**, repeat steps 2 and 3, and label the second result **Direct**.

Compare the EXE fingerprints first. If they match, look at **Standard input** and **Templot idle CPU**. A NULL handle means no input handle. NUL is an actual Windows device. An unknown result leaves the question open.

The [script](Check-Templot.ps1) reads two fields in the running program and checks the type of its input handle. It does not read keystrokes, change Templot settings or send results anywhere. [How to interpret the results](reports/564g-lazarus.md#checking-a-running-copy-of-templot).

## Run a comparison

1. Open [Actions → Templot idle CPU](https://github.com/Richard-Gnitnub/templot-idle/actions/workflows/idle.yml).
2. Select **Run workflow**. Choose the branch containing the experiment. For 566d, choose **Launch-options** or **Subsystem**. For staged 564G builds, choose **Source-564G**, **Trace-564G**, **Outline-564G** or **Reader-564G**. For **Lazarus-564G**, **Hidden-input-564G** or **Input-check**, select **Windows** only. **Input-check** uses synthetic test programs and prints the checks in the job log. For other experiments, choose **Windows**, **Linux-Wine** or **Both**.
3. For a Templot comparison, open the run and read each job's table on the **Summary** page. The measurements also appear in the job log.

Only people with write access can start the workflow here. Windows is the default. Each selected system gets one job with a **five-minute limit**. Both together can use up to ten runner minutes. There are no scheduled, push or pull request runs. One comparison runs at a time. No automatic job retries. The jobs upload no artifacts.

## What the tests measure

Each launch starts in a fresh folder. The helper opens the trackpad, handles known startup notices and waits for an active, idle trackpad to settle for two seconds. It times the Templot process and checks that the same trackpad is still active afterwards.

### Source-564G

Both programs start with the same [564G code files](https://85a.uk/templot/club/index.php?threads/564g-code-files.1602/). Both check `System.IsConsole` before writing the startup reminder or minimising the console. The idle code is unchanged. Both use the Default build mode, Free Pascal 3.2.2, Lazarus 4.2 libraries and the Win64 target. Only the compiler setting changes.

* **Console** (`-WC`) starts with a console and the graphical trackpad.
* **GUI** (`-WG`) starts with the graphical trackpad alone.

The maintainer stages the pair temporarily. Each job checks the archive, both file fingerprints and their Windows subsystem settings. Both use default launch flags. The order is console, GUI, GUI, console. Each idle sample lasts 20 seconds.

**All 564G tests need fresh staging for another run.** The temporary download link expires. The workflow stops if the files are missing or different. The 566d tests remain available independently.

### Trace-564G

This repeats the 564G comparison with counters in temporary copies of Templot and the Lazarus libraries. It answers three questions.

* Does Templot ask for another idle call straight away? A false value for `Done` means yes.
* Does Lazarus actually wait? The probe records completed waits, their duration and Windows messages.
* Which thread uses the CPU? Compare process CPU seconds with the initial Windows thread or the Linux process leader.

The probe reads the counters at the start and end of each sample. The idle handler writes no log files. The [decoder](idle_trace.py) checks the record and builds a second table in the run summary. Timings include calls that finish during the sample, so a wait can span the start or end.

### Outline-564G

Does loading the Free Vision text interface account for the extra CPU use? This test reuses the two instrumented builds from **Trace-564G** and adds a third. The third build, labelled **trimmed**, leaves out the unused `Outline` imports from Quick Set and the BOX file viewer. It uses the same graphical build settings and counters as **GUI**.

Each job verifies all three executables. It measures console, GUI and trimmed, then repeats in reverse order. Each sample lasts 10 seconds to fit six launches inside the five-minute limit.

### Reader-564G

Which calls return, and which thread spends the CPU time? The two builds with `Outline` use a [private observer](observe_winevent.py) in Free Pascal’s terminal reader. The third build is the same trimmed control as above. Each job takes two ten-second samples of each build. [The reader report](reports/564g-reader.md) explains the counters and their limits.

### Lazarus-564G

The Windows job starts the same instrumented GUI executable directly and via F9 in Lazarus 4.2 with and without FpDebug. It repeats those three cases in reverse order, with two console controls in between. Each run uses a fresh copy at the same pathname. The job checks the executable, IDE log, debugger status and input counters. This comparison needs temporary staging of the pinned IDE files and both reader builds. The [Bottles test](reports/564g-lazarus.md#what-made-the-difference-on-bottles) varies the input supplied to the IDE.

### Hidden-input-564G

The [native Windows test](reports/564g-lazarus.md#native-windows-with-a-hidden-console) supplies console input or the NUL device to Lazarus and repeats the F9 runs in reverse order. It then supplies both inputs directly to each of the same two 564G builds. The probe checks console visibility, process attachment and the input available to Templot. This uses the same staged files as Lazarus-564G.

### Subsystem

Windows reads a [setting in the executable](https://learn.microsoft.com/en-us/windows/win32/debug/pe-format#subsystem) to select its default console behaviour. The runner compares the original 566d file (`console`) with a temporary copy marked as a graphical application (`gui`). Both show the Templot trackpad. The launcher releases its own console and uses the same default launch flags for both.

The runner checks both SHA-256 fingerprints and verifies that only byte 220 changes, counting from zero. Each sample lasts 20 seconds. It runs console, GUI, GUI, console to check whether the order matters.

This experiment tests the Windows setting alone. The Pascal code is unchanged. A source rebuild could change startup code too. The test does not check whether Templot opens its own console later.

### Launch-options

Each of these three launches uses the original executable for an eight-second sample.

| Launch | Windows process option | Purpose |
| --- | --- | --- |
| console | `CREATE_NEW_CONSOLE` | Give Templot its own console. Templot can minimise it. |
| hidden | `CREATE_NO_WINDOW` | Start the console program without a visible console window. |
| detached | `DETACHED_PROCESS` | Start without inheriting a console. Standard streams go to NUL so startup text has somewhere to go. |

The graphical trackpad is present in all three cases. Linux uses Wine and a virtual display. Windows reads the child's [process times](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getprocesstimes). On Wine, the helper can receive [its own CPU time](https://github.com/wine-mirror/wine/blob/wine-9.0/dlls/ntdll/unix/process.c#L1176-L1204) when querying a child. The Linux job therefore reads [process counters](https://man7.org/linux/man-pages/man5/proc_pid_stat.5.html) for the unique Templot process and checks its start time and PID. This excludes the Wine server and desktop helpers.

## Read the results

**One core** is the easiest column to compare. A process using one full logical CPU shows 100% there. On a four-CPU machine it shows 25% under **Whole machine**. A failed startup, missing process or lost focus gives **Inconclusive** and fails the job. A zero reading means the counter registered no extra time during that sample.

If a launch stalls, open the job log and search for `[console]`, `[hidden]` or `[detached]`. Each shows the startup stage, window size, button IDs and actions. `click-posted` means the probe sent a click. `waiting-for-close` means the window was still open. The probe logs label categories without copying dialog text or screenshots.

Compare modes within each job first. A difference is a lead for further testing. These tests do not reproduce the Lazarus IDE or establish the cause of an idle loop. Hosted desktops and Wine can differ from a modeller's PC.

## Scope and checks

For 566d, the runner downloads the installer linked by Martin, verifies its SHA-256 and extracts only `templot_5.exe` with [innoextract](https://constexpr.org/innoextract/). It checks the executable's SHA-256 before launch. The program may show update or printer notices in this minimal setup. The repository contains no Templot files, track plans or screen captures. The test runs as an independent community investigation.

Run `python -B -m unittest -v` for offline checks. The measurement script expects a manually dispatched GitHub-hosted job. Version changes require a new file review and new fingerprints in the relevant script, [measure.py](measure.py), [compare.py](compare.py) or [builds.py](builds.py).
