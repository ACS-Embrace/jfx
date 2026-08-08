# ACS-Embrace/jfx — Project Instructions

**Version: 1.0**  — If you modify this file, increment this version number.

A fork of [openjdk/jfx](https://github.com/openjdk/jfx) carrying a small number of patches to the JavaFX
version Embrace's mobile app runs, plus the tooling to turn a patch into a usable SDK. Start with
[`embrace/README.md`](embrace/README.md).

## STOP — Hard rules seen before any tool call

- **Never alter or remove an upstream licence header.** Every patched file is GPLv2 with the Classpath
  exception, by Oracle's per-file designation. Removing the exception and distributing the result would
  likely pull other code under GPLv2.
- **Never merge `embrace/profiler` into `embrace/release`.** The profiler is measurement-only and must
  never ship. Merge onto a throwaway branch for measurement builds.
- **Run `git` from Windows, not WSL.** A `git diff` over `/mnt/c` on this 460 MB repo took over five
  minutes and had to be killed. WSL is needed only for the compiler.
- **A passing `verify-sdk.sh` does NOT mean the app renders.** Broken style matching runs *faster* than
  working style matching and leaves a healthy log. Four builds were recorded as working on log evidence
  alone (2026-08-05); all four were broken. **A device screenshot is required.**
- **Never hand-maintain the list of files to rebuild.** `build-sdk.sh` derives it from `git diff`. A
  hand-assembled set at mixed revisions failed silently and cost two days.

## STOP — Run the matching skill BEFORE touching anything

| Skill | Run it when you are… |
|-------|----------------------|
| `/patch-jfx` | Changing an existing patch, adding a new one, rebuilding the SDK, or cutting a release. |

## Where things live

| Kind of file | Location |
|---|---|
| Skills | `.claude/commands/<name>.md` |
| Build and verify tooling | `embrace/tools/` |
| Measurement tooling | `embrace/tools/measure/` |
| Per-release measurements | `embrace/measurements/<tag>.md` |
| Docs (chain to an app, measuring, licensing) | `embrace/docs/` |
| Releases and the tag scheme | `CHANGELOG.md` |
| Upstream's own tree | everything else — leave it alone unless a patch requires it |

## Branches

`embrace/release` ships (one commit per patch) · `embrace/base` holds tooling and docs ·
`embrace/profiler` is measurement-only. `build-sdk.sh` takes any **git ref**, so an individual commit
builds one patch in isolation.

## Reporting numbers

**A figure inside the noise floor must be labelled as such, not quoted as an effect.** The measured floor
on this device is 100–138% on large operations. Measurements carry their device and exact steps, or they
are not reproducible — see `embrace/docs/measuring.md`.
