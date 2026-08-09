---
description: Change, add or release a JavaFX patch in this fork — edit a patch branch, rebuild the static SDK, verify it, get it device-tested, tag and publish.
user_invocable: true
---

# /patch-jfx — Change a JavaFX patch and release it

Use this skill when you are **changing an existing patch, adding a new one, or cutting a release** in
this fork. For what the patches are and what each is worth, read [`embrace/README.md`](../../embrace/README.md).
For the path from here to a built app, [`embrace/docs/chain.md`](../../embrace/docs/chain.md). For
measuring, [`embrace/docs/measuring.md`](../../embrace/docs/measuring.md).

> **The one-line rule: the file list comes from `git`, never from a list anyone maintains.**
> A hand-assembled set of 13 of the 22 changed files, some at the base revision and others pulled from a
> later one, produced a build that rendered a **black screen with no error anywhere** and cost two days.
> `build-sdk.sh` derives everything from `git diff`. Never work around it.

## 1. Pick the right branch

| Branch | For |
|---|---|
| `embrace/release` | **the patches.** One commit per patch, so each stays independently cherry-pickable |
| `embrace/base` | tooling, `embrace/docs/`, `embrace/README.md` |
| `embrace/profiler` | the on-device profiler. **Measurement only — never merge into `embrace/release`** |

Tooling and docs go on `embrace/base`, then merge into the others:

```sh
git checkout embrace/base
# edit, commit
git checkout embrace/release && git merge --no-edit embrace/base
```

## 2. Make the change

**One patch per commit**, with a message stating the defect, the mechanism, and the measured effect if
known. Existing commits are the template.

Adding a new upstream backport: take **whole package trees at one upstream revision**, not cherry-picked
individual files.

```sh
git checkout <upstream-commit> -- modules/javafx.graphics/src/main/java/<package>
git rm <files that no longer exist at that revision>   # checkout will NOT delete these for you
```

Then prove the tree matches what you intended, which is cheap and catches a partial application
immediately:

```sh
git diff HEAD <upstream-commit> -- modules/javafx.graphics/src/main/java/<package>   # want: empty
```

## 3. Rebuild and verify

**On an SDK you have not patched before — a new platform, a new Gluon release, an unfamiliar machine —
check it is a valid base first.** A version label is not proof: two SDKs can carry the same version and
different Java, and patching the wrong base fails *silently*.

```sh
embrace/tools/check-base.sh /path/to/stock/sdk
```

It compares every source file in the SDK's `src.zip` against the blob git already has at the base tag, and
only fails if something that differs is **also** touched by `embrace/release`. Differences elsewhere are
Gluon's own platform work.

```sh
embrace/tools/build-sdk.sh embrace/release
embrace/tools/build-sdk.sh embrace/release --sdk /path/to/ios/sdk   # another platform, same ref
```

Takes **any git ref**, so `build-sdk.sh <commit>` gives you one patch in isolation. It derives the
compile set from git, expands to whole package trees, compiles at `--release 17`, swaps the `.class`
entries, and runs every gate.

**Read the output, do not just check the exit code.** Specifically:

- **`expanded to whole package trees: N -> M`** — M should be much larger than N. If it says
  `EMBRACE_MINIMAL`, expansion was disabled and the SDK is unsafe (see §6).
- **`pass-1 errors: N, tolerated`** — expected and fine. Pass 2 is the gate.
- **`deleted from <jar>: <class>`** — appears only when the patch removes a class upstream also removed.

## 4. Device test — mandatory, and a screenshot

**No amount of green from `verify-sdk.sh` establishes that the app renders.** Broken style matching runs
**faster** than working style matching and leaves a completely healthy log. **Four builds were recorded as
working on 2026-08-05 on log evidence alone; all four were broken.**

```sh
embrace/tools/build-sdk.sh embrace/release --out ~/jfx-sdk-test
export JAVAFX_STATIC_SDK_PATH=~/jfx-sdk-test
cd ~/EmbraceAPKBuilding && mvn -Pandroid gluonfx:build gluonfx:package
adb install -r target/gluonfx/aarch64-android/gvm/Embrace1.2.20.apk
adb shell am force-stop za.co.embrace.desktop
adb shell am start -n za.co.embrace.desktop/com.gluonhq.helloandroid.MainActivity
```

### First, prove the patched code reached the image — it costs seconds and saves device time

`verify-sdk.sh` says the SDK on disk is correctly patched. It does **not** say the build used it: an SDK
can be correct and still lose to a stale unpack directory, a second SDK at another version, or a
classpath surprise, and the build log will not necessarily say so.

```sh
# Android
embrace/tools/verify-image.sh ~/EmbraceAPKBuilding/target/gluonfx/aarch64-android/libEmbrace1.2.20.so
# iOS — the binary INSIDE the .app bundle, not the bundle or the .ipa
embrace/tools/verify-image.sh ~/EmbraceAPKBuilding/target/gluonfx/arm64-ios/Embrace1.2.20.app/Embrace1.2.20
```

It asks the image a two-sided question derived from git: classes this release **adds** must appear, and
the class it **deletes** must not. Both lists come from `git diff`, never a hand-maintained list.

**Do not substitute a marker-string grep for this.** That was tried first and it read `0` on a
**perfectly good** iOS build, which briefly looked like a failed link. `EmbraceCssPatch` is only
*reachable* when application code references it — which only the diagnostic tree does, via
`Class.forName` in `BuildIdentity`. A clean build correctly dead-strips it. **So `csspatch=` proves a
build is ours only when diagnostic logging is present, which is exactly when you least need proof.**

Confirm the log's `csspatch=` matches the build you meant to test **if you are on the diagnostic tree**
(on a clean tree there is no such line, and its absence means nothing). Then **ask the user to drive the
flow and take a screenshot**:

```sh
adb exec-out screencap -p > verify.png
```

What proves CSS is alive: cell background colours, coloured text, row striping, borders, checkbox skins,
toolbar icons. What a broken build looks like: unstyled defaults, or a black screen.

**Screenshots of application screens contain customer data — keep them out of this public repo.**

## 5. Release

```sh
# 1. measurements first: embrace/measurements/<tag>.md, per embrace/docs/measuring.md
# 2. CHANGELOG.md: what changed, what it is worth, what is NOT verified
# 3. tag, annotated, base in the name
git tag -a "embrace-jfx-21+12-vX.Y.Z" -F <message-file>
# 4. prove the tag rebuilds — a release that cannot is not a release
embrace/tools/build-sdk.sh "embrace-jfx-21+12-vX.Y.Z"
git push origin embrace/release "embrace-jfx-21+12-vX.Y.Z"
```

**A figure inside the noise floor must be labelled as such, not quoted as an effect.** The measured
floor is 100–138% on large operations. See `embrace/measurements/embrace-jfx-21+12-v1.0.0.md`.

### Publishing the SDK for builds that cannot run the tooling

```sh
embrace/tools/publish-sdk.sh <tag> android-aarch64 ~/jfx-sdk-<sha>
embrace/tools/publish-sdk.sh <tag> ios-arm64       ~/jfx-sdk-<sha>-ios
```

It verifies before publishing, names the asset exactly as Substrate will request it, and **fails if
GitHub stores a different name** — a silently renamed asset is a 404 at build time.

**The asset name is not cosmetic.** Substrate requests
`openjfx-${DEFAULT_JAVAFX_STATIC_SDK_VERSION}-${target}-static.zip`, so the published SDK version and the
constant in the Substrate fork have to agree. That version is **not** the release tag: the tag carries the
upstream JavaFX base (`21+12`), the constant carries the Gluon SDK version (`21-ea+11.3`). See
`embrace/docs/chain.md`.

Nothing else needs publishing — Substrate generates its own `.md5` after unzipping and never fetches one.

## 6. Gotchas

**Run `git` from Windows, not WSL.** WSL only needs to run the compiler.

```sh
# WRONG — >5 minutes on this 460 MB repo over /mnt/c, had to be killed
wsl bash -c "cd /mnt/c/.../EmbraceJfx && git diff --stat"
# CORRECT — native git on a Windows-hosted repo
pwsh -c "cd C:\Users\acs\Documents\GitHub\EmbraceJfx; git diff --stat"
```

**`git checkout <branch> -- <file>` destroys uncommitted edits to that file.** It does not move them.

```sh
# WRONG — silently discards your working-tree changes
git checkout embrace/base && git checkout embrace/release -- embrace/tools/build-sdk.sh
# CORRECT — switch first, with a clean tree, then edit
git checkout embrace/base   # verify: git status --porcelain is empty
```

**Never compile only the files git reports as changed.** Unchanged classes keep the jar's original
`.class` files, whose constant pools hold descriptors for the **old** signatures. A patch that changes a
public API leaves them stale, and it fails at runtime — or silently, on a path only some screens reach.
`EMBRACE_MINIMAL=1` exists only for diagnosing whether an expansion caused a problem; **never ship its
output.**

**Never merge `embrace/profiler` into `embrace/release`.** For a measurement build, merge onto a throwaway
branch instead:

```sh
git checkout -b tmp/measure embrace/release && git merge embrace/profiler
```

**Never alter or remove an upstream licence header.** JavaFX is GPLv2 with the Classpath exception;
removing the exception from a file and distributing it would likely pull other code under GPLv2. See
[`embrace/docs/licensing.md`](../../embrace/docs/licensing.md).
