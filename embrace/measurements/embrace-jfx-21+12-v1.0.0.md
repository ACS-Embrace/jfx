# Measurements — `embrace-jfx-21+12-v1.0.0`

Base: upstream JavaFX **`21+12`** · Gluon static SDK **`21-ea+11.3`** (android-aarch64)
Measured: **2026-08-07**

Two patches, measured separately and together. Every figure below comes from an on-device run of a
fixed flow; nothing is extrapolated or modelled.

---

## Environment

| | |
|---|---|
| Device | **Huawei P20 Lite**, model `ANE-LX1`, device `HWANE` |
| SoC | HiSilicon **Kirin 659** (`ro.board.platform = hi6250`), **8 cores** |
| RAM | **3,874,248 kB** (~3.7 GB). **`MemFree` ~130 MB while idle** — see the noise section |
| OS | **Android 9**, API level **28** |
| ABI | `arm64-v8a` |
| Screen | **1080 x 2280** physical, density **480** (360 x 760 dp) |
| SIM | **None.** Few other apps installed, which is why this device was chosen |
| Toolchain | Gluon GraalVM `22.1.0.1-Final` (Java 17); JavaFX runtime reports `21-internal+11.2-2024-03-05` |
| App | Embrace Desktop mobile, `1.2.20.9` |

Read from the device with `adb shell getprop`, `/proc/meminfo`, `/proc/cpuinfo`, `wm size`,
`wm density`.

## The flow

Driven by hand, identically on every build. **Pauses between steps are deliberate and are not
measured** — each pulse is timed from its own start to its own end, so waiting cannot inflate any
figure. Gaps of 46, 31 and 84 seconds were observed and none of it is counted.

1. Log in
2. Open the **Technology Team Contacts** program through the menu
3. Enter contact number **31**
4. Navigate to the **Customers** tab
5. **Wait for the screen to load fully, including the table contents** — the load is staged, and the
   table populates seconds after the fields do
6. **Maximise** the table, wait for it to load
7. **Top back button** to navigate back
8. **Quit button** back to the contact-number field on the opening screen

## What was built

| Label | Contents | Ref |
|---|---|---|
| stock | base, no patches | `21+12` |
| backport only | JDK-8322964 alone | backport commit |
| our fix only | `RefList` fix alone | base + the fix |
| both | as shipped | `embrace/release` |

All four additionally carried the profiler branch, which is why the shipping build was verified
separately (see the caveats).

---

## Results

### The 2x2 — 10 operations matched across all four builds

| | no backport | + backport | backport's effect |
|---|---:|---:|---:|
| **no our fix** | **49,987 ms / 49.99 s** | **44,261 ms / 44.26 s** | **-11%** ⚠️ *inside noise* |
| **+ our fix** | **22,013 ms / 22.01 s** | **14,446 ms / 14.45 s** | **-34%** |
| **our fix's effect** | **-56%** | **-67%** | |

### Per operation, all four builds

| Operation | stock | backport only | our fix only | both | total |
|---|---:|---:|---:|---:|---:|
| Table load | 13,454 ms / 13.45 s | 10,284 / 10.28 s | 8,554 / 8.55 s | **4,480 / 4.48 s** | -67% |
| Maximise | 13,343 ms / 13.34 s | 13,194 / 13.19 s | 2,102 / 2.10 s | **1,606 / 1.61 s** | **-88%** |
| Quit-away | 12,097 ms / 12.10 s | 12,761 / 12.76 s | 4,825 / 4.83 s | **1,903 / 1.90 s** | **-84%** |
| Combo re-open | 4,134 ms / 4.13 s | 2,060 / 2.06 s | 1,480 / 1.48 s | **1,474 / 1.47 s** | -64% |
| Program open | 3,341 ms / 3.34 s | 2,945 / 2.94 s | 2,307 / 2.31 s | **2,160 / 2.16 s** | -35% |
| Spanning-table open | 2,722 ms / 2.72 s | 1,946 / 1.95 s | 1,787 / 1.79 s | **1,902 / 1.90 s** | -30% |
| **Total (10 ops)** | **49,987 / 49.99 s** | **44,261 / 44.26 s** | **22,013 / 22.01 s** | **14,446 / 14.45 s** | **-71%** |
| of which matching | 45,340 / 45.34 s | 39,283 / 39.28 s | 12,344 / 12.34 s | 9,434 / 9.43 s | -79% |

### The backport, on medians of 3 passes — 18 operations

| | our fix | + backport | |
|---|---:|---:|---:|
| **Freeze time** | **26,088 ms / 26.09 s** | **18,702 ms / 18.70 s** | **-28%** |
| Matching (inclusive) | 8,507 / 8.51 s | 4,835 / 4.83 s | -43% |
| css bracket | 15,111 / 15.11 s | 10,438 / 10.44 s | -31% |

**-28% on medians against -30% and -34% from single runs, so the figure survives repetition.**

---

## Why the ordering matters

**The upstream backport on its own is worth nothing measurable.** Both patches live inside
`CssStyleHelper.createStyleHelper`, which is **91% of freeze time on an unpatched build** (45,340 ms of
49,987 ms). Our fix removes an O(nodes × parents) identity scan in `StyleManager.RefList.add` that
accounts for roughly **93% of matching time on the worst operation**; only once that is gone does the
upstream commit's own target become the majority of what remains.

**Amdahl's law, not redundancy.** So the backport goes from -11% alone to -34% on top of our fix, and
**our fix is effectively a prerequisite**. Shipped alone, the backport would have measured inside the
noise floor and would reasonably have been abandoned.

It is also not uniform. On the combo re-open the backport alone does nearly all the work (4.13 s to
2.06 s) and our fix adds nothing on top. On maximise and quit-away only our fix moves anything. On the
table load both contribute.

---

## Method, and how to reproduce

- **Pairing key: `(reapplyCss count, nodesVisited, transitionToState count)`** — all determined by the
  scene graph, none by how long anything took. An operation is only ever compared when the same nodes
  were provably processed.
- **Never pair by order** (builds produce different numbers of slow pulses, so indices drift) and
  **never by rank** (that compares whichever operation happened to be slowest, which invalidated an
  earlier day of percentages).
- **Same-work check before believing any improvement:** `nodesVisited` and `transitionToState` counts
  were identical between builds on 8 of 9 operations. Identical counts with less time means the same
  work went faster; falling counts would mean less work happened.
- Tools: `embrace/tools/measure/` — `parse-pulses.py`, `compare3.py`, `matrix4.py`, `medians.py`,
  `diag-scope.py`.

---

## Caveats — read these before quoting any figure

- **The measured noise floor is 100 to 138% on large operations**, not the ~30% originally assumed.
  Identical build, identical flow, identical node counts: quit-away 1,658 / 1,818 / 4,162 ms (+138%),
  maximise 2,341 / 3,083 / 5,415 ms (+100%), table load 4,250 / 4,508 / 7,011 ms (+61%). Since the work
  is provably identical, this is device state — most plausibly garbage collection inside the pulse or
  CPU frequency scaling, and the ~130 MB of free memory is consistent with that.
- **⚠️ The -11% backport-alone figure is INSIDE that noise floor** and must not be read as a real
  effect. What the data supports is narrower: the backport alone produces nothing comparable to our fix
  on maximise (13,194 ms against 2,341-5,415 ms).
- **Quote the aggregate and maximise.** Maximise is the most reliable operation (4,697 nodes in all six
  passes) and **the only one whose distributions separate cleanly** between builds: 2,341-5,415 ms
  without the backport against 1,363-1,704 ms with it, no overlap. Quit-away, program open and
  spanning-table open all have overlapping ranges and their individual deltas are **not** established.
- **The table load is the least reliable** despite being the longest: its node count varied 6,068 /
  6,238 / 6,874 / 6,947 across passes, so it is not even the same work run to run.
- **These measure the freeze, not the wait.** Login to a populated table is ~19 slow pulses, about 31 s
  of blocked UI on stock against 15 s patched — but wall-clock for that stretch was ~95 s and ~116 s
  respectively, because it is dominated by server round trips and human pace that the patches do not
  touch. **Felt improvement will not track these percentages.**
- **Server and network time cannot be in these figures.** The profiler brackets `Scene.pulse()` on the
  FX thread and sums every phase inside it; the unaccounted remainder was **exactly 0 ms on all 30 slow
  pulses**. Server work runs on the command thread, outside pulses entirely.
- **Applying (`transitionToState`) is unresolved.** It read +48%, +3%, -43% and then -31% on medians
  across different comparisons. No direction is claimed.
- **Every measured build carried the profiler.** The shipping SDK does not, so it is a different
  artifact and was verified separately: screenshot-confirmed rendering on device, zero
  `NoSuchMethodError`/`NoClassDefFoundError`, one pre-existing unrelated `SocketException` in the whole
  session.
- **One pass unexplained:** a program-open pass at 356 ms against 2,831 and 3,329 at the same node
  count. Possibly a mis-clustered record. Recorded rather than smoothed away.
- **One run per build for the 2x2**, three passes each for the medians table.
