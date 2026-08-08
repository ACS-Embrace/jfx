#!/bin/bash
#
# publish-sdk.sh - package a built SDK under the name Substrate will ask for, and upload it to the
#                  GitHub release for a tag.
#
#   usage: publish-sdk.sh <release-tag> <target> <built-sdk-dir> [--sdk-version <v>] [--dry-run]
#
#   e.g.   publish-sdk.sh embrace-jfx-21+12-v1.0.0 android-aarch64 ~/jfx-sdk-v1.0.0
#          publish-sdk.sh embrace-jfx-21+12-v1.0.0 ios-arm64       ~/jfx-sdk-v1.0.0-ios
#
# Substrate builds its download URL as JAVAFX_STATIC_URL + "openjfx-${version}-${target}-static.zip"
# [FileDeps.java:53-54], where ${version} is its DEFAULT_JAVAFX_STATIC_SDK_VERSION [Constants.java:141].
# So the asset name is not cosmetic: get it wrong and Substrate 404s.
#
# TWO VERSIONS ARE IN PLAY AND THEY ARE NOT THE SAME THING. Keep them straight:
#   - the release tag carries the UPSTREAM JAVAFX base we patch ...... 21+12
#   - Substrate's constant carries the GLUON STATIC SDK version ...... 21-ea+11.3
# --sdk-version sets the second one. Defaulting it from the tag would be wrong.
#
# NO CHECKSUM FILE IS PUBLISHED, deliberately. Substrate generates the .md5 itself after unzipping
# [FileOps.java:630 and :695] and nothing fetches one from the server, so there is nothing to upload.
#
# NOTE ON '+': GitHub rewrites some characters in release asset filenames, so the default version below
# avoids '+' entirely rather than relying on it surviving. The script verifies the name GitHub actually
# stored and fails if it was altered - a silently renamed asset is a 404 at build time.
#
set -euo pipefail

TAG=${1:?usage: publish-sdk.sh <release-tag> <target> <built-sdk-dir> [--sdk-version <v>] [--dry-run]}
TARGET=${2:?missing <target>, e.g. android-aarch64 or ios-arm64}
BUILT=${3:?missing <built-sdk-dir>}
shift 3
SDKVER="21-ea-11.3-embrace-1.0.0"
DRY=0
while [ $# -gt 0 ]; do
  case "$1" in
    --sdk-version) SDKVER=$2; shift 2 ;;
    --dry-run)     DRY=1; shift ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
done

case "$SDKVER" in
  *+*) echo "!! --sdk-version contains '+', which GitHub may rewrite in an asset name. Pick one without." >&2; exit 2 ;;
esac
[ -d "$BUILT/lib" ] || { echo "!! $BUILT does not look like a built SDK (no lib/)" >&2; exit 1; }

# Resolve the GitHub CLI. The SDK build runs under WSL (that is where the compiler is), but gh is often
# only installed on the Windows side, so 'gh' alone is not enough. Override with GH=/path/to/gh.
GH=${GH:-}
if [ -z "$GH" ]; then
  if   command -v gh     >/dev/null 2>&1; then GH=gh
  elif command -v gh.exe >/dev/null 2>&1; then GH=gh.exe
  elif [ -x "/mnt/c/Program Files/GitHub CLI/gh.exe" ]; then GH="/mnt/c/Program Files/GitHub CLI/gh.exe"
  else
    echo "!! GitHub CLI not found. Install it, or set GH=/path/to/gh" >&2
    echo "   (on WSL with gh installed on Windows: GH='/mnt/c/Program Files/GitHub CLI/gh.exe')" >&2
    exit 1
  fi
fi

ASSET="openjfx-${SDKVER}-${TARGET}-static.zip"
WORK=$(mktemp -d); trap 'rm -rf "$WORK"' EXIT

echo "=== publish-sdk ==="
echo "   release tag      : $TAG"
echo "   target           : $TARGET"
echo "   built sdk        : $BUILT"
echo "   sdk version      : $SDKVER   (this is what Substrate's constant must be set to)"
echo "   asset name       : $ASSET"
[ "$DRY" = "1" ] && echo "   MODE             : dry run, nothing will be uploaded"

# ---- verify before publishing. Never publish an SDK that has not passed its own gates. -----------
echo
"$(dirname "$0")/verify-sdk.sh" "$BUILT" || { echo "!! refusing to publish an SDK that fails verification" >&2; exit 1; }

# ---- package in Gluon's own shape: sdk/ at the root ---------------------------------------------
echo
echo "=== package ==="
mkdir -p "$WORK/stage"
cp -a "$BUILT" "$WORK/stage/sdk"
( cd "$WORK/stage" && zip -q -r "$WORK/$ASSET" sdk )
echo "   $ASSET  $(du -h "$WORK/$ASSET" | cut -f1)"
echo "   contains: $(unzip -l "$WORK/$ASSET" 'sdk/lib/*.jar' | grep -c '\.jar$') jars, src.zip: $(unzip -l "$WORK/$ASSET" 'sdk/src.zip' | grep -c 'src.zip')"

if [ "$DRY" = "1" ]; then
  echo
  echo "DRY RUN complete. Would upload $ASSET to release $TAG."
  echo "Then set Substrate's DEFAULT_JAVAFX_STATIC_SDK_VERSION to: $SDKVER"
  exit 0
fi

# ---- upload -------------------------------------------------------------------------------------
# A Windows gh.exe cannot read a WSL path like /tmp/..., so when gh is the Windows binary the asset is
# staged somewhere Windows can see and handed over as a Windows path.
UPLOAD="$WORK/$ASSET"
case "$GH" in
  /mnt/*|*.exe)
    WINTMP=$(wslpath "$(cmd.exe /c 'echo %TEMP%' 2>/dev/null | tr -d '\r\n')" 2>/dev/null || true)
    [ -n "$WINTMP" ] && [ -d "$WINTMP" ] || WINTMP=/mnt/c/Windows/Temp
    STAGE="$WINTMP/embrace-publish-$$"
    mkdir -p "$STAGE" || { echo "!! cannot stage on the Windows side ($STAGE). Set GH to a Linux gh." >&2; exit 1; }
    cp "$WORK/$ASSET" "$STAGE/$ASSET"
    UPLOAD=$(wslpath -w "$STAGE/$ASSET")
    trap 'rm -rf "$WORK" "$STAGE"' EXIT
    echo "   (staged for the Windows gh at $UPLOAD)"
    ;;
esac

echo
echo "=== upload to the GitHub release ==="
if ! "$GH" release view "$TAG" >/dev/null 2>&1; then
  echo "   release $TAG does not exist yet; creating it from the tag"
  "$GH" release create "$TAG" --title "$TAG" --notes "Patched JavaFX static SDKs. See CHANGELOG.md and embrace/measurements/$TAG.md."
fi
"$GH" release upload "$TAG" "$UPLOAD" --clobber
echo

# ---- confirm GitHub stored the name we asked for. A rewritten name is a 404 at build time. ------
STORED=$("$GH" release view "$TAG" --json assets --jq ".assets[].name" | grep -F "$ASSET" || true)
if [ "$STORED" = "$ASSET" ]; then
  echo "   asset name confirmed unchanged: $ASSET"
else
  echo "   !! GitHub stored a DIFFERENT name than requested. Substrate would 404 on this."
  echo "      asked for : $ASSET"
  echo "      stored    : $("$GH" release view "$TAG" --json assets --jq '.assets[].name' | tr '\n' ' ')"
  exit 1
fi

URL=$("$GH" release view "$TAG" --json assets --jq ".assets[] | select(.name==\"$ASSET\") | .url")
echo
echo "PUBLISHED"
echo "   asset : $URL"
echo
echo "To make Substrate fetch it, in the fork:"
echo "   Constants.java  DEFAULT_JAVAFX_STATIC_SDK_VERSION = \"$SDKVER\""
echo "   FileDeps.java   JAVAFX_STATIC_URL -> the release's download base (prefer making it configurable"
echo "                   rather than hardcoding a host; a forked constant must be re-forked every merge)"
echo "Until then, the environment-variable path still works and needs no Substrate change at all:"
echo "   export JAVAFX_STATIC_SDK_PATH=$BUILT"
