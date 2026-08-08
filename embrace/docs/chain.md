# From a source change here to a built app

Five links. Most changes only need the first two.

```
  this repo                    build-sdk.sh          a patched static SDK directory
      |                                                        |
      +-- git commit ------------------------------------------>+
                                                               |
                                        JAVAFX_STATIC_SDK_PATH  |  (the short path)
                                                               v
                                     Substrate --> gluonfx-maven-plugin --> APK / IPA
                                        ^                  ^                    ^
                                        |                  |                    |
                                  a published zip     a plugin version    the app's pom
                                    (the long path)
```

## The short path: env var, no version bumps at all

This is how every measurement in `embrace/measurements/` was produced, and it is what to use for
anything that is not a formal release.

```sh
embrace/tools/build-sdk.sh embrace/release
export JAVAFX_STATIC_SDK_PATH=~/jfx-sdk-<sha>
cd ~/EmbraceAPKBuilding
mvn -Pandroid gluonfx:build gluonfx:package
```

Substrate reads that variable directly [`InternalProjectConfiguration.java:94-107`] and requires the
directory to contain `lib/javafx.base.jar` and `lib/javafx.graphics.jar`, which `verify-sdk.sh` gate 4
checks before you get a confusing Maven error instead.

**Nothing in Substrate, the plugin or the app's pom needs to change.** No version bump anywhere.

**One consequence worth knowing:** a custom SDK location **bypasses Substrate's MD5 verification**
[`FileDeps.java:268` — `} else if (!customJavaFXLocation && configuration.isEnableCheckHash()) {`]. That
is why a hand-patched SDK works at all. It also means the download path below is **not** equivalent and
needs its own verification.

## The long path: a published SDK, for a real release

Needed when the SDK must resolve on a machine that has not run the tooling — CI, or another developer.

Substrate builds the download URL from two hardcoded pieces:

| What | Where | Current value |
|---|---|---|
| Base URL | `FileDeps.java:54` | `https://download2.gluonhq.com/substrate/javafxstaticsdk/` |
| Zip name | `FileDeps.java:53` | `openjfx-${version}-${target}-static${variant}.zip` |
| Version | `Constants.java:141` | `21-ea+11.3` |

Both the URL and the version are `private static final`, so **there is no supported way to point
Substrate elsewhere without changing our fork.** When that happens, prefer making the URL
**configurable** (a system property or environment variable) over hardcoding an Embrace host: a forked
constant has to be re-forked on every upstream merge, whereas a configurable seam survives.

**No checksum file is published, and none is needed** [VERIFIED `FileOps.java:630` and `:695`]. Substrate
**generates** the `.md5` itself after unzipping and nothing fetches one from the server. The hash file
exists to detect local corruption on later runs, not to verify provenance. That closes what looked like
the riskiest part of this route.

### Step 1 is done: the assets are published

`embrace/tools/publish-sdk.sh` packages a built SDK under the exact name Substrate will request and
uploads it to the release. Already done for `embrace-jfx-21+12-v1.0.0`:

| | |
|---|---|
| Download base | `https://github.com/ACS-Embrace/jfx/releases/download/embrace-jfx-21+12-v1.0.0/` |
| Android asset | `openjfx-21-ea-11.3-embrace-1.0.0-android-aarch64-static.zip` (24 MB) |
| iOS asset | `openjfx-21-ea-11.3-embrace-1.0.0-ios-arm64-static.zip` (27 MB) |

**Both verified fetchable by plain HTTP GET (200).** The `+` in the tag works either literally or as
`%2B` — both forms return 200, so either can go in the constant.

**Two versions are in play and they are not the same thing.** The release tag carries the **upstream
JavaFX** base we patch (`21+12`); Substrate's constant carries the **Gluon static SDK** version
(`21-ea+11.3`). The published SDK version is therefore its own string, `21-ea-11.3-embrace-1.0.0`,
deliberately **without a `+`** so nothing depends on that character surviving a filename or a URL.

### Steps 2 to 4: the version chain, in order

2. **Substrate fork** — set `DEFAULT_JAVAFX_STATIC_SDK_VERSION = "21-ea-11.3-embrace-1.0.0"`
   [`Constants.java:141`] and point `JAVAFX_STATIC_URL` [`FileDeps.java:54`] at the download base above.
   Prefer making that URL **configurable** over hardcoding it: a forked constant must be re-forked on
   every upstream merge, a configurable seam survives. Publish.
3. **`gluonfx-maven-plugin` fork** — repoint at the new Substrate version, publish. Embrace publishes
   both to `https://embrace-maven-archive.s3.us-east-2.amazonaws.com/releases/`
   [`EmbraceAPKBuilding/pom.xml:64-66`].
4. **`EmbraceAPKBuilding/pom.xml:28`** — bump `<gluonfx.maven.plugin.version>`, currently
   `1.1.20-SNAPSHOT`.

Then confirm a build resolves the SDK **by download** rather than by environment variable, since the two
take different code paths through `FileDeps`.

**Keep the environment-variable route even after this lands.** It is how you test a patch without
publishing it, and it is the only route that needs no version bumps at all.

## Two Substrate lines, one SDK

The patches compile at `--release 17`, producing class file **61**, which is why a single SDK serves
both lines. Class file compatibility runs one way only: a Java-17 native-image **cannot** read class
file 66, but a newer native-image reads 61 perfectly well.

| Line | Toolchain | Substrate | Plugin |
|---|---|---|---|
| **Current, shipping** | Gluon GraalVM `22.1.0.1-Final` (Java 17) | `0.1.28-SNAPSHOT` | `1.1.20-SNAPSHOT` |
| **Newer** | GraalVM 23 + JavaFX 21 | `0.1.30-SNAPSHOT` | `1.1.22-SNAPSHOT` |

`verify-sdk.sh` gate 5 sweeps every class in every jar and fails if anything exceeds 61, so an SDK that
would break the shipping line cannot pass silently.

**Verified so far:** the structural half only. Every class is 61, so nothing can be rejected for being
too new. **Whether native-image 23 accepts the patched SDK end to end has not been tested.**

⚠️ **Unresolved:** the Substrate fork's `gradle.properties` reads `0.1.28-SNAPSHOT` while the toolchain
work recorded publishing `0.1.30-SNAPSHOT`. Reconcile that before touching the long path, rather than
guessing which is live.

## iOS, and any other platform

The JavaFX Java code is platform-independent. **Only the prebuilt static SDK differs**, so the same ref
builds every platform and there is no second code base to keep in step:

```sh
embrace/tools/check-base.sh /path/to/stock/sdk          # FIRST - is it a valid base?
embrace/tools/build-sdk.sh  embrace/release --sdk /path/to/stock/sdk
```

**Verified 2026-08-08, not assumed.** `check-base.sh` was run against both stock SDKs and they are
identical in every respect: **2,292 source files byte-identical to upstream `21+12`**, the same **single**
differing file (`javafx.graphics/com/sun/javafx/tk/quantum/WindowStage.java`, which no patch touches), and
the same 110 SDK-only files (109 generated WebKit DOM bindings, one build-stamped `VersionInfo.java`). The
iOS build then produced exactly the same result as Android: 259 files, 1,041 classes, zero errors.

**Always run `check-base.sh` on an SDK you have not patched before.** A version label is not proof: two
SDKs can carry the same version and different Java, and the failure mode for patching the wrong base is
silent.

### Where the SDKs live on the Mac

```
~/.gluon/substrate/javafxStaticSdk/<version>/<target>/sdk
~/.gluon/substrate/openjfx-<version>-<target>-static.zip     # the downloaded artifact
```

Observed 2026-08-08: versions `21-ea+11.1`, `21-ea+11.2`, `21-ea+11.3`, `24-ea+7.1`; targets
**`ios-arm64`** (note: *not* `ios-aarch64`), `darwin-aarch64`, `darwin-x86_64`. The `24-ea+7.1` line is
the JavaFX 24 that was rejected for a render regression — leave it alone.

**Prefer the zip over the unpacked directory** when moving an SDK between machines: it is a single file
and it is the pristine artifact rather than a possibly-modified copy.

**A `darwin-x86_64` static SDK exists at the same version**, so these patches would apply to a
native-image **Mac** build too. That is not a current path — the Mac installers are jpackage builds of a
normal JVM app, which use ordinary JavaFX jars and no static SDK — but if `gluonfx.target=host` is ever
built on the Mac, the same tooling covers it with no changes.

## Rebuilding a past release

```sh
embrace/tools/build-sdk.sh embrace-jfx-21+12-v1.0.0
```

Tags are buildable by design, and each is checked at release time. `build-sdk.sh` takes **any** git ref,
so an individual commit gives you that patch in isolation — which is how each was measured separately.
