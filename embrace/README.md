# Embrace JavaFX patches

This is a fork of [openjdk/jfx](https://github.com/openjdk/jfx). It carries a small number of patches
to JavaFX, applied to the version Embrace's mobile app actually runs, together with the tooling that
turns a patch into a usable SDK and the measurements that justify each one.

**Nothing here is built from scratch.** Gluon publishes a prebuilt *static SDK* of JavaFX for
native-image. We recompile the handful of files a patch changes and swap the resulting `.class` entries
into that SDK's jars. That is the whole mechanism.

## Why a fork rather than a folder of patch files

An earlier attempt kept the patch as a hand-maintained list of changed files. It was built from 13 of
the 22 files that had actually changed, with some files at the base revision and others pulled from a
later one. Files in the same subsystem then disagreed about each other's contracts and **failed
silently** - no exception, no error in the log, just a black screen. It cost two days.

A git ref is a consistent tree by construction, so that state cannot be produced by accident.
`build-sdk.sh` derives its file list from `git diff`, never from a list anyone maintains. That is the
single most important design decision in this repo.

It also means the upstream commits stay upstream commits, which is the cleanest position for
attribution under the GPL.

## Layout

| Path | What |
|---|---|
| `embrace/tools/check-base.sh` | **run this first on an unfamiliar SDK** — is it a valid base to patch? |
| `embrace/tools/build-sdk.sh` | produce a patched SDK from any git ref |
| `embrace/tools/verify-sdk.sh` | the gates a patched SDK must pass |
| `embrace/tools/publish-sdk.sh` | package a built SDK under the name Substrate requests, and upload it to the release |
| `embrace/tools/measure/` | parse and compare on-device captures |
| `embrace/tools/instruments/` | the generators that produced the profiler branch |
| `embrace/measurements/` | the numbers behind each release, with environment and exact steps |
| [`embrace/docs/chain.md`](docs/chain.md) | from a change here to a built app, and every version bump involved |
| [`embrace/docs/measuring.md`](docs/measuring.md) | the device, the exact flow, and how to compare runs |
| [`embrace/docs/licensing.md`](docs/licensing.md) | GPLv2 + Classpath exception, and what it requires of us |
| [`CHANGELOG.md`](../CHANGELOG.md) | releases, the tag scheme, and what each patch is worth |

## Branches

| Branch | What | Ships? |
|---|---|---|
| `embrace/base` | upstream `21+12` plus this tooling, no functional change | reference only |
| `embrace/profiler` | the on-device profiler instruments | **never** - measurement only |
| `embrace/release` | the patches, one commit each | **yes** |

`build-sdk.sh` takes any **git ref**, not a branch name, so building at an individual commit on
`embrace/release` gives you that patch in isolation. That is how each patch was measured separately.

## The patches

Deliberately **not** one branch each. A per-patch branch would be a label pointing into
`embrace/release`'s own history, which is what a tag is for rather than a branch, and either kind of
label goes stale silently if the branch is ever rebased onto a newer base. The commits carry the
information instead:

| Patch | Build it alone with | Worth |
|---|---|---|
| Backport JDK-8322964, CSS selector matching | `build-sdk.sh 089b491b21` | -28% freeze time, **but only once the `RefList` fix is present**. Alone it measures -11%, inside the noise floor. |
| Quadratic scan in `StyleManager.RefList.add` (ours) | `build-sdk.sh embrace/release` | -56% freeze time. Worst single operation 13,343 ms to 2,102 ms. |
| Both | `build-sdk.sh embrace/release` | -71% freeze time |

The ordering is not incidental. Both patches sit inside `createStyleHelper`, which is **91% of freeze
time** on an unpatched build. Our fix removes an O(nodes x parents) scan that accounts for roughly 93%
of matching time on the worst operation; only once that is gone does the upstream commit's own target
become the majority of what remains. So the upstream backport on its own is not measurably worth
anything, and would have been abandoned if measured that way. See `embrace/measurements/`.

`git log --oneline 21+12..embrace/release` lists the current commits, since the SHAs above will move
if the branch is ever rebased.

## Prerequisites

Two things this repo cannot contain, both of which you must already have:

1. **A Java 17 or newer compiler.** The build always passes `--release 17`, so a newer JDK is fine.
   If Gluon's GraalVM is present at the usual path it is used by default, since that is the compiler the
   patches were originally proven with. Override with `JAVAC=/path/to/javac`.
2. **A Gluon JavaFX static SDK** to patch. By default
   `~/.gluon/substrate/javafxStaticSdk/21-ea+11.3/android-aarch64/sdk`, which Substrate downloads on its
   first build. Override with `JAVAFX_STATIC_SDK=/path/to/sdk`, which is also how you build for iOS:
   same ref, different SDK.

## Usage

```sh
embrace/tools/build-sdk.sh embrace/release
export JAVAFX_STATIC_SDK_PATH=~/jfx-sdk-<sha>
# then build the app as usual; Substrate picks the SDK up from that variable
```

**Working on the patches themselves?** Open this repo in Claude Code and run **`/patch-jfx`**. It covers
picking the right branch, taking whole package trees at one upstream revision, rebuilding, the device test
and its screenshot requirement, cutting a release, and the handful of ways this repo bites (including two
that cost real time). `CLAUDE.md` carries the hard rules.

`--release 17` is not incidental. Class file compatibility runs one way: a Java-17 native-image cannot
read class file 66, but a newer one reads class file 61 perfectly well. Targeting 17 therefore produces
**one** SDK that works on both the current Gluon GraalVM 22.1.0.1 line and the newer GraalVM 23 line.
Compiling on a newer JDK without `--release` would silently produce an SDK that only works on the newer
one.

## A warning about verification

`verify-sdk.sh` checks structure: jars intact, marker present, no dangling references to removed
classes, class file version. **It cannot tell you whether the app renders.** Broken style matching runs
*fast* and leaves a completely healthy log, which is how four separate builds were recorded as working
when all four were broken. Every release needs a screenshot on a real device.

## Licence

JavaFX is GPLv2 with the Classpath Exception, and so are the patches here. See
`embrace/docs/licensing.md`. Do not alter or remove the licence headers in any upstream file.
