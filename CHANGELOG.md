# Changelog

Embrace's patches to JavaFX. Upstream's own history is not repeated here; this records only what we
add on top, and what each addition is measured to be worth.

## Tag scheme

```
embrace-jfx-<base>-vMAJOR.MINOR.PATCH
```

`<base>` is the **upstream JavaFX tag the patches apply to**, carried in the tag name deliberately. Two
releases with different bases are not comparable and cannot be swapped for each other, and the failure
that cost this project two days was caused by files at mixed revisions. Making the base impossible to
misread is worth the longer tag.

- **MAJOR** — the base moved, or a patch changed behaviour incompatibly.
- **MINOR** — a patch added or removed.
- **PATCH** — a fix or tooling change with no effect on what the patches do.

Every release carries a measurements file under `embrace/measurements/<tag>.md` with the device, the
exact steps, the per-patch figures and the noise floor. A figure that falls inside the noise floor is
labelled as such rather than quoted as an effect.

---

## Unreleased

Tooling only; the patches themselves are unchanged from `v1.0.0`, so no new tag yet.

- **New `embrace/tools/verify-image.sh`** answers the question that comes *after* `verify-sdk.sh`: not
  "is this SDK patched" but **"is that SDK's code in the binary I am about to install"**. An SDK can be
  correct on disk and still lose to a stale unpack directory or a second SDK at another version, with
  nothing in the build log saying so. It asks the linked image a two-sided question derived from
  `git diff`: the classes this release **adds** must appear, and the class it **deletes** must not.
  Validated against Android and iOS images known to link the patched SDK, and against a jar, an `.aab`
  and a bad ref, each of which refuses rather than passing. **The failing side is not yet exercised** —
  no stock-linked image existed to run it against, and the script says so in its own header.
  - **It replaces a check that was wrong.** Grepping an image for the `EmbraceCssPatch` marker string
    read `0` on a **perfectly good** iOS build. The marker is compiled into the SDK but is only
    *reachable* when application code references it, which only the diagnostic tree does, via
    `Class.forName` in `BuildIdentity`; a clean build correctly dead-strips it. So the marker witnesses
    a build only when diagnostic logging is present — exactly when proof is least needed. Added and
    deleted classes need no cooperation from application code.
  - Two bugs caught by testing it before trusting it, both worth recording. Requiring *every* added
    class to be present **failed the known-good build**, because `native-image` retains a class-name
    string only when something needs one (`CssUtil` is linked but never named); the rule is now *at
    least one* added class present, with the deleted-class side kept strict. And a failed `git` call
    produced an empty class list that was reported as "no structural witness" — a clean pass on a check
    that never ran, the same fault gate 3 below was fixed for.
- **New `embrace/tools/check-base.sh`** answers the question the tooling could not: *is this stock SDK a
  valid base to patch at all?* It compares every source file in an SDK's `src.zip` against the blob git
  holds at the base tag, and fails only if something differing is **also** touched by `embrace/release`.
  Run it on any SDK not patched before — a version label is not proof, and patching the wrong base fails
  *silently*.
- **`verify-sdk.sh` gate 5 now sweeps every class in every jar** for its class file version, instead of
  reading only the marker. The marker is compiled by a separate `javac` call, so it could be 61 while
  the patched classes were not — the gate could have passed on an SDK that breaks the Java 17 line. On
  `v1.0.0` the highest version across all six jars is 61.
- **Gate 3 no longer reports a check it did not run.** Without a deletion list it printed "no upstream
  deletions at this ref, nothing to check", which reads as a pass on a release that *does* delete
  `StyleClassSet`. It now says the check was skipped and why.

### iOS, now verified rather than assumed (2026-08-08)

`check-base.sh` against both stock SDKs shows them **identical in every respect**: 2,292 source files
byte-identical to upstream `21+12`, the same **single** differing file
(`javafx.graphics/com/sun/javafx/tk/quantum/WindowStage.java`, which no patch touches), and the same 110
SDK-only files (109 generated WebKit DOM bindings, one build-stamped `VersionInfo.java`). The iOS build
from `embrace-jfx-21+12-v1.0.0` produced exactly the same result as Android: 259 files, 1,041 classes,
zero errors, all gates green.

**So the v1.0.0 patches apply to iOS unchanged, and "the Java is platform-independent, only the SDK
differs" is proven at whole-SDK level rather than assumed.**

**The iOS device run passed, screenshot-verified on a real iPhone.** The spanned table renders correctly in
both normal and maximised layouts: cell background colours, coloured text, row striping, borders, checkbox
skins, and — the sharpest signal available — a **`:focused` pseudo-class** ring and a styled active tab.
This release reshapes exactly that machinery (`PseudoClassState`, `ImmutablePseudoClassSetsCache`,
`BitSet`), so pseudo-class states rendering correctly is stronger evidence than the colours are. Column
spanning works in both layouts.

Ran on the **Java 17** Substrate line. The GraalVM 23 line is still untested.

## `embrace-jfx-21+12-v1.0.0` — 2026-08-08

First release. Base: upstream JavaFX **`21+12`**, which is what Gluon's `21-ea+11.3` static SDK
contains (verified by blob hash: the SDK's Java is pristine upstream, one one-line difference across the
entire SDK, unrelated to CSS).

Measurements: [`embrace/measurements/embrace-jfx-21+12-v1.0.0.md`](embrace/measurements/embrace-jfx-21+12-v1.0.0.md)

### Added

**Backport of JDK-8322964 — optimise the performance of CSS selector matching.**
Taken as the entire CSS subsystem at upstream `b08d7bbf83`, not as cherry-picked commits. The
functional change comes from four upstream commits: `5e145cc06e` (8199216), `1dff7a1618` (8322795, a
mandatory guard against a 10x regression the prerequisite introduces), `b08d7bbf83` (8322964, the
target) and `48be7d36d5` (8324182). Deletes `StyleClassSet`, adds `CssUtil`, `FixedCapacitySet` and
`ImmutablePseudoClassSetsCache`.

**Fix for a quadratic scan in `StyleManager.RefList.add` (ours, not upstream).**
`add()` scanned the whole list on every call, dereferencing a weak reference per entry, to decide
whether the key was already present. The list holds one entry per distinct `Parent` using a stylesheet,
so the cost is O(nodes × parents). Measured at **178,546,175 scan iterations for a single screen**,
about 111 ns each, roughly 19.8 s inside one CSS pass. Replaced with an `IdentityHashMap` membership
index — the test `add()` performs is identity-based, so this is an exact substitute, and the list, its
ordering and its `WeakReference` semantics are unchanged. Scan iterations drop to **2,339,346, a 98.7%
reduction**. This defect is present in current JavaFX master.

### Measured

On a Huawei P20 Lite, over a fixed hand-driven flow:

| | freeze time | |
|---|---:|---:|
| stock | 49,987 ms / 49.99 s | |
| + backport only | 44,261 ms / 44.26 s | **-11%** ⚠️ inside the noise floor |
| + our fix only | 22,013 ms / 22.01 s | **-56%** |
| + both | **14,446 ms / 14.45 s** | **-71%** |

Worst single operation, maximising a large table: **13,343 ms → 1,606 ms**.

**The order matters, and it is not intuitive.** Both patches live inside the same method, which is 91%
of freeze time unpatched. Our fix removes a scan accounting for ~93% of matching time on the worst
operation; only then does the upstream commit have anything substantial left to optimise. **So the
upstream backport alone is worth nothing measurable, and our fix is effectively a prerequisite for it.**
On medians of three passes the backport contributes **-28%** once our fix is present.

### Verified

- The backported tree is **byte-identical** to upstream `b08d7bbf83` over the CSS paths.
- Compiles at `--release 17` with zero errors, so one SDK serves both the current Gluon GraalVM
  `22.1.0.1` (Java 17) line and the newer GraalVM 23 line.
- `StyleClassSet` removed with **no dangling references anywhere in the SDK**.
- **Screenshot-verified rendering on a real device**, on the shipping build with no profiler in it.
  Structural checks cannot establish this: broken style matching runs *fast* and leaves a healthy log,
  which is how four earlier builds were wrongly recorded as working.
- Whole-session device log: zero `NoSuchMethodError`, `NoClassDefFoundError` or
  `IncompatibleClassChangeError`; one pre-existing, unrelated `SocketException`.

### Not verified

- **iOS.** The same patch source should apply with only the SDK path changed, but no iOS SDK has been
  patched or run yet, and it is unconfirmed whether the iOS SDK's JavaFX is also pristine `21+12`.
- **The GraalVM 23 line.** Class file 61 is readable by a newer native-image and the patches have been
  observed running on GraalVM 23 previously, but not from a `--release`-built SDK.
