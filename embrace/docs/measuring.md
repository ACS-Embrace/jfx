# Measurement protocol

**Why this exists:** a percentage with no device and no navigation attached is not reproducible. Every
entry in `embrace/measurements/<tag>.md` must carry this environment and this flow, or state exactly how
it deviated.

Measuring needs the profiler, which is a **separate branch and never ships**:

```sh
git checkout -b tmp/measure embrace/release
git merge embrace/profiler          # touches disjoint files, so no conflicts
embrace/tools/build-sdk.sh tmp/measure
```

Merge onto an individual commit rather than the branch tip to measure one patch in isolation.

---

## Environment

| | |
|---|---|
| Device | **Huawei P20 Lite**, model `ANE-LX1`, device `HWANE` |
| SoC | HiSilicon **Kirin 659** (`ro.board.platform = hi6250`), **8 cores** |
| RAM | **3,874,248 kB** (~3.7 GB). **`MemFree` observed at only ~130 MB** while idle |
| OS | **Android 9**, API level **28** |
| ABI | `arm64-v8a` |
| Screen | **1080 x 2280** physical, density **480** (so 360 x 760 dp) |
| SIM | **None.** Very few other apps installed, which is why this device was chosen |
| Toolchain | Gluon GraalVM `22.1.0.1-Final` (Java 17), JavaFX static SDK `21-ea+11.3`, JavaFX runtime reports `21-internal+11.2-2024-03-05` |
| Build id in log | `csspatch=<arm>` on the `BuildIdentity` line, so every capture self-identifies |

[VERIFIED 2026-08-07 via `adb shell getprop`, `/proc/meminfo`, `/proc/cpuinfo`, `wm size`, `wm density`.]

**The low free memory is worth carrying forward**, not just recording. The measured run-to-run spread on
large operations reached 138% on identical code, and memory pressure driving garbage collection inside
the pulse is the leading explanation. A device with more headroom would likely be quieter, so this
figure is part of the result, not background.

## Capture

1. `adb logcat -G 16M` **first**. The 256 KB default ring buffer overflowed once and destroyed a whole
   run's data.
2. `adb logcat -c`, then `adb logcat > <capture>.txt` for the whole session.
3. `adb shell am force-stop za.co.embrace.desktop` then
   `adb shell am start -n za.co.embrace.desktop/com.gluonhq.helloandroid.MainActivity` per pass, so every
   pass is a cold start.
4. Confirm `csspatch=` in the log matches the intended build **before** the user drives anything.

Note: the device is visible to **Windows** `adb` (`C:\platform-tools\adb.exe`), not WSL's (no USB
passthrough). Install across the boundary from the WSL path via `\\wsl.localhost\Ubuntu\...`.

## The flow, in the user's words

> Login, Open the Technology Team Contacts Program through the menu, Entering the contact number 31,
> navigating to the Customers tab, waiting for the screen to load fully (including the table contents),
> maximising the table, waiting for it to load, using the top back button to navigate back then the quit
> button to go from the Customers tab back to the original contacts number field on the opening screen.

As numbered steps:

1. Log in
2. Open the **Technology Team Contacts** program through the menu
3. Enter contact number **31**
4. Navigate to the **Customers** tab
5. **Wait for the screen to load fully, including the table contents.** Not just the fields and the table
   outline; the staged load means the table populates seconds after the fields do
6. **Maximise** the table, and wait for it to load
7. **Top back button** to navigate back
8. **Quit button** to return from the Customers tab to the contact-number field on the opening screen

**Pauses are deliberate and are not measured.** Each pulse is timed from its own start to its own end, so
waiting between steps cannot inflate any figure. Inter-pulse gaps of 46 s, 31 s and 84 s were observed
and none of it is counted. Wait as long as needed for each step to visibly settle.

**Do not improvise extra navigation.** It does not corrupt the paired figures (the strict key rejects
unmatched operations), but it does add unpaired rows and it changes the whole-capture totals.

## How operations map onto the log

The profiler labels every slow pulse with what is on screen. The correspondence, established 2026-08-07:

| Step | Log signature | Stock time |
|---|---|---|
| 2, program open | `reapplyCss=145`, 1,954 nodes, focus `ManualShowComboBox` | 3,341 ms |
| 4, Customers tab / spanning table | `reapplyCss=110`, 802-813 nodes, focus `ColumnSpanningTreeTable` | 2,722 ms |
| 5, table populates | `reapplyCss=1554`, ~6,068-6,947 nodes, focus `FastStackPane` | 13,454 ms |
| 6, maximise | `reapplyCss=7`, 4,697 nodes, focus `CustomIconButton` | 13,343 ms |
| 7, back | `reapplyCss=1`, 6,947 nodes | 4,441 ms |
| 8, quit | `reapplyCss=1`, 4,637 nodes | 12,097 ms |

**Maximise is the reference operation.** It reported 4,697 nodes in all six passes across both arms, and
it is the only operation whose distributions separate cleanly between builds. Quote it.

**The table load is the least reliable** despite being the longest: its node count varied 6,068 / 6,238 /
6,874 / 6,947 across passes, so it is not even the same work run to run.

## Analysis rules

- **Pair on `(reapplyCss, nodesVisited, transitionToState)`**, all scene-graph determined. Never pair by
  order (slow-pulse counts differ, so indices drift) and never by rank (that compares whichever
  operation happened to be slowest, which invalidated a day of earlier percentages).
- **At least 3 passes per build**, and report **median with the observed min-max range**. A single pass
  cannot set a figure.
- **State the noise floor** alongside any percentage, and **label any figure inside it as such**.
- **Screenshot, not logs.** Dead styling renders wrongly while leaving a perfectly healthy log; four
  "works" verdicts were wrong on 2026-08-05 for exactly this reason.
- **Check `nodesVisited` and `transitionToState` are unchanged** between builds before believing an
  improvement. Identical counts with less time means the same work went faster; falling counts mean less
  work happened.

## Tooling

In `embrace/tools/measure/`: `parse-pulses.py` (one capture), `compare3.py` (two, strict key),
`matrix4.py` (four-arm table), `medians.py` (median of repeats), `diag-scope.py` (timeline plus the
`unaccounted` check that proves no server time leaked in).
