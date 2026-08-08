#!/bin/bash
#
# verify-sdk.sh - the gates a patched SDK must pass before it is allowed anywhere near a device.
#
#   usage: verify-sdk.sh <sdk-path> [expected-marker] [deleted-sources-file]
#
# These gates exist because of specific past failures, noted per gate. None of them can catch a
# rendering fault: dead style matching runs FAST and leaves a completely healthy log. A screenshot on
# a real device is still required and no amount of green here replaces it.
#
set -uo pipefail

SDK=${1:?usage: verify-sdk.sh <sdk-path> [expected-marker] [deleted-sources-file]}
WANT_MARKER=${2:-}
DELETED=${3:-}
FAIL=0

fail() { echo "   FAIL: $*"; FAIL=1; }
ok()   { echo "   ok  : $*"; }

echo "=== verify-sdk: $SDK ==="

# ---- gate 1: the jars are intact -------------------------------------------------------------
# A jar can be left corrupt by an interrupted zip -d, and native-image's failure then looks like
# something else entirely.
for j in "$SDK"/lib/javafx.*.jar; do
  if unzip -t "$j" >/dev/null 2>&1; then ok "$(basename "$j") intact"
  else fail "$(basename "$j") is CORRUPT"; fi
done

# ---- gate 2: the marker is present and correct ----------------------------------------------
# Without this a device can be running a different build than the one under test, which is exactly
# how a whole day's arms got mislabelled once.
MARKER=$(unzip -p "$SDK/lib/javafx.graphics.jar" 'com/sun/javafx/css/EmbraceCssPatch.class' 2>/dev/null \
         | strings | grep -m1 -E '^[0-9]+[.+]|^21\+|^embrace|[0-9a-f]{7,}' || true)
if [ -z "$MARKER" ]; then
  fail "no marker class in javafx.graphics.jar"
elif [ -n "$WANT_MARKER" ] && ! unzip -p "$SDK/lib/javafx.graphics.jar" 'com/sun/javafx/css/EmbraceCssPatch.class' 2>/dev/null | strings | grep -qF "$WANT_MARKER"; then
  fail "marker present but does not contain '$WANT_MARKER'"
else
  ok "marker present${WANT_MARKER:+ and contains '$WANT_MARKER'}"
fi

# ---- gate 3: no dangling references to classes we removed -----------------------------------
# THE gate that would have caught the two-day failure. b08d7bbf83 deletes StyleClassSet; if any class
# anywhere in the SDK still references a deleted type, the build fails at runtime with no useful
# error - or worse, silently, because the reference sits on a path that only some screens reach.
if [ -z "$DELETED" ]; then
  echo "   SKIP: no deletion list supplied, so dangling references were NOT checked."
  echo "         build-sdk.sh passes this automatically; a standalone run cannot know what was removed."
elif [ -s "$DELETED" ]; then
  while read -r f; do
    m=$(echo "$f" | cut -d/ -f2)
    internal=$(echo "$f" | sed "s#^modules/$m/src/main/java/##; s#\.java\$##")
    HITS=0
    for j in "$SDK"/lib/javafx.*.jar; do
      n=$(unzip -p "$j" '*.class' 2>/dev/null | strings | grep -c "$internal" || true)
      if [ "${n:-0}" != "0" ]; then fail "$(basename "$j") still references removed $internal ($n hits)"; HITS=1; fi
    done
    [ "$HITS" = "0" ] && ok "no references remain to removed $internal"
  done < "$DELETED"
else
  ok "no upstream deletions at this ref, nothing to check"
fi

# ---- gate 4: the SDK still looks like an SDK -------------------------------------------------
# Substrate requires these two before it will accept a custom location
# (InternalProjectConfiguration.java:94-107). Catching it here beats a confusing maven failure.
for req in javafx.base.jar javafx.graphics.jar; do
  if [ -f "$SDK/lib/$req" ]; then ok "$req present"
  else fail "$req MISSING - substrate will reject this SDK"; fi
done

# ---- gate 5: class file version is 17-compatible ---------------------------------------------
# One artifact must serve both substrate lines. Class file compatibility runs one way: a Java-17
# native-image cannot read class file 66, but the GraalVM 23 line reads 61 fine. So anything above 61
# in the classes WE produced would silently break the currently shipping line.
# Checking only the marker was NOT enough: the marker is compiled by a separate javac call, so it can
# be 61 while the patched classes are not. That would let this gate pass on an SDK that breaks the
# Java 17 line. Sweep every class in every jar instead.
TMPCF=$(mktemp -d)
WORST=0; WORSTNAME=""
for j in "$SDK"/lib/javafx.*.jar; do
  rm -rf "$TMPCF/x"; mkdir -p "$TMPCF/x"
  ( cd "$TMPCF/x" && unzip -qq -o "$j" '*.class' 2>/dev/null ) || true
  while IFS= read -r c; do
    v=$(od -An -tu1 -j6 -N2 "$c" | awk '{print $1*256+$2}')
    if [ -n "$v" ] && [ "$v" -gt "$WORST" ]; then WORST=$v; WORSTNAME="$(basename "$j"):${c#"$TMPCF"/x/}"; fi
  done < <(find "$TMPCF/x" -name '*.class')
done
rm -rf "$TMPCF"
if [ "$WORST" = "0" ]; then
  fail "could not read any class file version"
elif [ "$WORST" -le 61 ]; then
  ok "highest class file version across ALL jars is $WORST (<= 61, so both substrate lines can read it)"
else
  fail "class file version $WORST found in $WORSTNAME - above 61, so this SDK would break the Java 17 line"
fi

echo
if [ "$FAIL" = "0" ]; then
  echo "   ALL GATES PASSED."
  echo "   NOT verified here: that it RENDERS. Dead style matching runs fast and logs cleanly."
  echo "   A device screenshot is still required."
else
  echo "   *** VERIFICATION FAILED ***"
fi
exit $FAIL
