#!/bin/bash
#
# verify-image.sh - did the patched JavaFX actually get LINKED into a built native image?
#
#   usage: verify-image.sh <linked-native-image> [ref] [base]
#          ref  defaults to embrace/release, base to $EMBRACE_BASE or 21+12
#          set EMBRACE_REPO if running this script from outside the fork
#
#   Android: target/gluonfx/aarch64-android/libEmbrace<ver>.so
#   iOS    : target/gluonfx/arm64-ios/Embrace<ver>.app/Embrace<ver>   (INSIDE the .app bundle)
#
# Point it at the linked image, NOT at a jar: jar entries are deflated, so no class name is
# readable and the control below will (correctly) refuse to report anything. For jars use
# verify-sdk.sh, which answers the other question.
#
# verify-sdk.sh answers "is this SDK correctly patched". This answers the DIFFERENT question that
# comes after it: "is that SDK's code in the thing I am about to install". An SDK can sit correctly
# on disk and still lose to a stale unpack directory, a second SDK at another version, or a
# classpath surprise - and nothing in the build log necessarily says so.
#
# WHY THIS EXISTS (2026-08-09). The first attempt at this question grepped the binary for the
# EmbraceCssPatch marker string. It read 0 on a perfectly good iOS build and briefly looked like a
# failed link. The marker is compiled into the SDK, but it is only REACHABLE if application code
# references it - which only the diagnostic tree does, via Class.forName in BuildIdentity. On a clean
# build native-image dead-strips it, correctly. So the marker proves a build is ours only when
# diagnostic logging is present, which is exactly when you least need proof.
#
# The witness used here needs no cooperation from application code: this patch set ADDS classes and
# DELETES one, so the binary is asked a two-sided question. Both lists are derived from git, never
# hand-maintained - the same rule the whole repo runs on, for the same reason (a hand-assembled file
# set failed silently for two days).
#
# Validated before first use, against a build independently known to link the patched SDK (Android,
# marker in the linked jar plus csspatch= logged on device): FixedCapacitySet 9,
# ImmutablePseudoClassSetsCache 1, StyleClassSet 0. An iOS build off the same release gave identical
# counts. Also checked: a jar, an .aab and a bad ref all refuse rather than pass, and the .so and APK
# both pass (an APK stores the .so uncompressed, so it reads the same).
#
# LIMITATION, stated because it matters (2026-08-09): the FAILING side has never been exercised. No
# stock-linked image existed on the machine to run it against, so "a stock build trips the
# StyleClassSet gate" rests on StyleClassSet being reachable in stock JavaFX, which is reasoned, not
# measured. The passing side is measured on two platforms. If you ever build a deliberately stock
# image, run this against it and replace this paragraph with the result.
#
# What this CANNOT tell you: whether it renders. Dead style matching runs fast and logs cleanly.
# A device screenshot is still required.
#
set -uo pipefail

BIN=${1:?usage: verify-image.sh <linked-native-image> [ref] [base]}
REF=${2:-embrace/release}
BASE=${3:-${EMBRACE_BASE:-21+12}}
REPO=${EMBRACE_REPO:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}
FAIL=0

fail() { echo "   FAIL: $*"; FAIL=1; }
ok()   { echo "   ok  : $*"; }

[ -f "$BIN" ] || { echo "   FAIL: no such file: $BIN"; exit 1; }

echo "=== verify-image: $(basename "$BIN") ($(wc -c < "$BIN" | tr -d ' ') bytes) ==="
echo "    against $BASE..$REF in $REPO"

# ---- the repo and both refs must resolve, or this cannot run ----------------------------------
# A gate that cannot run must SAY SO, never look green. The first version of this script derived an
# empty class list from a failed git call and reported "no structural witness" - a clean pass on a
# check that had not happened. That is the same fault verify-sdk.sh gate 3 was fixed for. Copying
# this script somewhere else is what triggered it, so set EMBRACE_REPO when running it out of tree.
git -C "$REPO" rev-parse --git-dir >/dev/null 2>&1 \
  || { echo "   FAIL: $REPO is not a git repo. Run this from the fork, or set EMBRACE_REPO."; exit 1; }
for r in "$BASE" "$REF"; do
  git -C "$REPO" rev-parse --verify --quiet "$r" >/dev/null \
    || { echo "   FAIL: ref '$r' does not resolve in $REPO. Fetch tags, or pass the right base/ref."; exit 1; }
done

# ---- derive both witness lists from git, never by hand ---------------------------------------
# package-info.java and package.html are dropped: they carry no class name that survives into an
# image, so their absence would be a false alarm in either direction.
srcs_to_fqcn() {
  grep -E '\.java$' | grep -v '/package-info\.java$' \
    | sed -E 's#^modules/[^/]+/src/main/java/##; s#\.java$##; s#/#.#g'
}
ADD_RAW=$(git -C "$REPO" diff --name-only --diff-filter=A "$BASE".."$REF" -- 'modules/*') || \
  { echo "   FAIL: git diff (added) failed - refusing to report a result from an empty list."; exit 1; }
DEL_RAW=$(git -C "$REPO" diff --name-only --diff-filter=D "$BASE".."$REF" -- 'modules/*') || \
  { echo "   FAIL: git diff (deleted) failed - refusing to report a result from an empty list."; exit 1; }
ADDED=$(printf '%s\n'   "$ADD_RAW" | srcs_to_fqcn | sort -u)
REMOVED=$(printf '%s\n' "$DEL_RAW" | srcs_to_fqcn | sort -u)

if [ -z "$ADDED" ] && [ -z "$REMOVED" ]; then
  echo "   SKIP: $REF genuinely adds and deletes no classes against $BASE (git ran fine), so there is"
  echo "         no structural witness. This ref can only be confirmed by behaviour, not inspection."
  exit 0
fi

# ---- one strings pass, reused ------------------------------------------------------------------
# Scanning a 150 MB image once per symbol is the same repeated-process trap that once hung
# check-base.sh for ten minutes. Extract once, grep the extract.
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
strings -a "$BIN" > "$TMP/s.txt" 2>/dev/null || true
[ -s "$TMP/s.txt" ] || { fail "strings produced nothing - unreadable or unsupported format"; exit 1; }

# ---- the control comes FIRST, so a row of zeroes can never be read as a pass -------------------
CTRL=$(grep -c 'javafx\.scene' "$TMP/s.txt" || true)
if [ "${CTRL:-0}" -lt 100 ]; then
  fail "control 'javafx.scene' found only ${CTRL:-0} times - JavaFX class names are not visible in"
  echo "         this file, so every count below would be meaningless. Refusing to report."
  echo "         Most likely causes: this is a JAR or other archive (entries are deflated - use"
  echo "         verify-sdk.sh instead), an .aab/.ipa wrapper rather than the image, or on macOS the"
  echo "         .app bundle directory rather than the binary INSIDE it."
  exit 1
fi
ok "control: 'javafx.scene' appears $CTRL times, so class names ARE visible here"

echo
echo "   PATCHED-ONLY - added by $REF, so a stock build cannot contain these:"
# Requiring EVERY added class was the first version's rule and it FAILED THE KNOWN-GOOD BUILD.
# native-image keeps a class-name string only when something needs one (reflection, exception
# messages, toString). A class can be compiled in with its name nowhere in the image, and a class
# nothing calls is stripped outright. So one absent name proves nothing; what carries evidence is
# that AT LEAST ONE added class is visible, since a stock build cannot show even one.
PRESENT=0
for c in $ADDED; do
  n=$(grep -c "$(echo "$c" | sed 's/\./\\./g')" "$TMP/s.txt" || true)
  if [ "${n:-0}" != "0" ]; then ok "$c present ($n)"; PRESENT=$((PRESENT+1))
  else echo "   note: $c name not retained - inconclusive on its own, see the header"; fi
done
if [ "$PRESENT" = "0" ]; then
  fail "not ONE of the added classes is visible - this image does not look patched"
else
  ok "$PRESENT of $(echo "$ADDED" | grep -c .) added classes visible, which a stock build cannot do"
fi

echo
echo "   STOCK-ONLY - deleted by $REF, so a patched build must NOT contain these:"
# This side is strict, and can be: a name present here means the stock class is genuinely reachable.
for c in $REMOVED; do
  n=$(grep -c "$(echo "$c" | sed 's/\./\\./g')" "$TMP/s.txt" || true)
  if [ "${n:-0}" != "0" ]; then fail "$c PRESENT ($n) - stock JavaFX appears to be linked"
  else ok "$c absent, as it must be"; fi
done

echo
if [ "$FAIL" = "0" ]; then
  echo "   THE PATCHED JAVAFX IS LINKED INTO THIS IMAGE."
  echo "   NOT verified here: that it RENDERS. Dead style matching runs fast and logs cleanly,"
  echo "   so a device screenshot is still required."
else
  echo "   *** VERIFICATION FAILED - do not treat this build as patched ***"
fi
exit $FAIL
