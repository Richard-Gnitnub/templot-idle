# Templot 564G idle CPU results

**Console support kept idle CPU use low on both systems.** With the trackpad active and no mouse action, the GUI-only build used a full logical CPU on Windows. On Ubuntu with Wine 9.0 it used about 42% of a logical CPU. The console build recorded at most 0.20% of one logical CPU in any sample.

| System | With console, one logical CPU | Without console, one logical CPU | With console, whole machine | Without console, whole machine |
| --- | ---: | ---: | ---: | ---: |
| Windows Server 2022 | 0.00% | 100.00% | 0.00% | 25.00% |
| Ubuntu 24.04 and Wine 9.0 | 0.15–0.20% | 41.14–42.25% | 0.04–0.05% | 10.29–10.56% |

Figures show the two observed readings or their range. Each runner had four logical CPUs. Each measurement lasted 20 seconds. Zero means the counter recorded no additional process time. The Wine figures exclude separate helper processes.

## What this means

Keep console support for now. The high reading returned on both GUI-only launches and fell again on the last console launch. This experiment reproduced the symptom on 564G. It cannot establish which code causes it or how 566d behaves.

## [Windows Server 2022](https://github.com/Richard-Gnitnub/templot-idle/actions/runs/50927616209/job/157211605740)

PASS in 2 min 05 s.

| Build and trial | State | CPU seconds | Elapsed seconds | Logical CPUs | One logical CPU | Whole machine |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| console-1 | trackpad | 0.000 | 20.015 | 4 | 0.00% | 0.00% |
| gui-1 | trackpad | 20.000 | 20.000 | 4 | 100.00% | 25.00% |
| gui-2 | trackpad | 20.000 | 20.000 | 4 | 100.00% | 25.00% |
| console-2 | trackpad | 0.000 | 20.016 | 4 | 0.00% | 0.00% |

## [Ubuntu 24.04 with Wine](https://github.com/Richard-Gnitnub/templot-idle/actions/runs/50927616209/job/157211606393)

PASS in 3 min 12 s.

| Build and trial | State | CPU seconds | Elapsed seconds | Logical CPUs | One logical CPU | Whole machine |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| console-1 | trackpad | 0.030 | 19.998 | 4 | 0.15% | 0.04% |
| gui-1 | trackpad | 8.230 | 20.003 | 4 | 41.14% | 10.29% |
| gui-2 | trackpad | 8.450 | 19.998 | 4 | 42.25% | 10.56% |
| console-2 | trackpad | 0.040 | 20.001 | 4 | 0.20% | 0.05% |

## Evidence

[Download the eight readings](564g-baseline.csv)

The [564G Club archive](https://85a.uk/templot/club/index.php?threads/564g-code-files.1602/) was built for Win64 with Free Pascal 3.2.2 and Lazarus 4.2 libraries in Default mode. Both copies guard startup text and console minimisation with `System.IsConsole`. Idle handling is unchanged. Only `-WC` (console) versus `-WG` (GUI) differs between the build configurations.

The probe launched each copy into a clean folder using identical flags. It checked the active trackpad, allowed two seconds to settle and checked the same window again after the sample. The two editions ran in reverse order for the second pair.

One [GitHub Actions run](https://github.com/Richard-Gnitnub/templot-idle/actions/runs/50927616209) at [commit 76663be](https://github.com/Richard-Gnitnub/templot-idle/commit/76663be9e84976d80d24739962175d671e7e0a8e). Each job had a five-minute limit. Both verified the same pair of locally compiled Win64 executables. No installed copy or personal preferences were used.
