#!/bin/bash
#
# build-sdk.sh - produce a patched Gluon JavaFX static SDK from a git ref.
#
#   usage: build-sdk.sh <git-ref> [--sdk <path>] [--out <path>] [--base <tag>]
#
# The file list is DERIVED FROM GIT, never hand-maintained. That is the whole point of this script:
# an earlier hand-assembled set of 13 of 22 changed files, with some at the base and others at a
# later revision, produced a build that rendered a black screen with no error anywhere and cost two
# days. A git ref is a consistent tree by construction, so that state cannot be built by accident.
#
# Takes a REF, not a branch, so building at an individual commit reproduces a single patch in
# isolation (see embrace/docs/measuring.md).
#
set -euo pipefail

BASE=${EMBRACE_BASE:-21+12}
SDK=${JAVAFX_STATIC_SDK:-$HOME/.gluon/substrate/javafxStaticSdk/21-ea+11.3/android-aarch64/sdk}
OUT=""
REF=""

while [ $# -gt 0 ]; do
  case "$1" in
    --sdk)  SDK=$2; shift 2 ;;
    --out)  OUT=$2; shift 2 ;;
    --base) BASE=$2; shift 2 ;;
    -*)     echo "unknown option: $1" >&2; exit 2 ;;
    *)      REF=$1; shift ;;
  esac
done
[ -n "$REF" ] || { echo "usage: build-sdk.sh <git-ref> [--sdk <path>] [--out <path>] [--base <tag>]" >&2; exit 2; }

REPO=$(git rev-parse --show-toplevel)
SHA=$(git rev-parse --short "$REF")
LABEL=$(git describe --tags --always "$REF" 2>/dev/null || echo "$SHA")
[ -n "$OUT" ] || OUT="$HOME/jfx-sdk-$SHA"
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

# A Java 17 compiler, or any newer one: we always pass --release 17 so the output is class file 61,
# which BOTH substrate lines can consume. This is one-directional: a Java-17 native-image cannot read
# class file 66, but the GraalVM 23 line reads 61 fine. Compiling without --release on a newer JDK
# would silently produce an SDK that only works on the newer line and breaks the shipping one.
GLUON_JAVAC=$HOME/Gluon/GraalVM/graalvm-svm-java17-linux-gluon-22.1.0.1-Final/graalvm-svm-java17-linux-gluon-22.1.0.1-Final/bin/javac
JAVAC=${JAVAC:-$([ -x "$GLUON_JAVAC" ] && echo "$GLUON_JAVAC" || echo javac)}

echo "=== build-sdk ==="
echo "   ref      : $REF  ($SHA, $LABEL)"
echo "   base     : $BASE"
echo "   sdk      : $SDK"
echo "   out      : $OUT"
echo "   javac    : $JAVAC"
[ -d "$SDK/lib" ] || { echo "!! no lib/ under $SDK" >&2; exit 1; }

# ---------------------------------------------------------------- 1. the file sets, from git
# Restricted to modules/*/src/main/java so tests and build files never enter the compile set, and
# split by status so upstream DELETIONS are handled: b08d7bbf83 deletes StyleClassSet.java, and a
# naive --name-only list would try to compile a file that no longer exists.
PATHSPEC='modules/*/src/main/java/**/*.java'
git -C "$REPO" diff --name-only --diff-filter=ACMR "$BASE".."$REF" -- "$PATHSPEC" | sort > "$WORK/compile.txt"
git -C "$REPO" diff --name-only --diff-filter=D    "$BASE".."$REF" -- "$PATHSPEC" | sort > "$WORK/delete.txt"
NC=$(wc -l < "$WORK/compile.txt"); ND=$(wc -l < "$WORK/delete.txt")
echo
echo "=== 1. file sets derived from git ==="
echo "   changed: $NC"
echo "   deleted upstream: $ND"
[ "$ND" = "0" ] || sed 's/^/      - /' "$WORK/delete.txt"
if [ "$NC" = "0" ] && [ "$ND" = "0" ]; then
  echo "   (no functional change at this ref; the SDK will differ only by the marker class)"
fi

# --- expand to whole package trees -------------------------------------------------------------
# Recompiling ONLY the changed files is not safe. Unchanged classes keep the jar's original .class
# files, whose constant pools hold descriptors for the OLD signatures. This range changes Match's
# public API and removes StyleClassSet, so an unchanged class calling either would carry a stale
# reference and fail at runtime - or silently, on a path only some screens reach.
#
# So expand to every .java file in the package tree of each changed file. That is a superset of the
# 78-file set proven on device, and it is derived from git rather than maintained by anyone.
if [ "$NC" != "0" ] && [ "${EMBRACE_MINIMAL:-0}" != "1" ]; then
  : > "$WORK/dirs.txt"
  while read -r f; do dirname "$f"; done < "$WORK/compile.txt" | sort -u > "$WORK/dirs.txt"
  # drop directories that are inside another listed directory, so trees are not walked twice
  : > "$WORK/roots.txt"
  while read -r d; do
    keep=1
    while read -r o; do
      [ "$d" = "$o" ] && continue
      case "$d/" in "$o"/*) keep=0; break ;; esac
    done < "$WORK/dirs.txt"
    [ "$keep" = "1" ] && echo "$d" >> "$WORK/roots.txt"
  done < "$WORK/dirs.txt"
  git -C "$REPO" ls-tree -r --name-only "$REF" -- $(cat "$WORK/roots.txt") \
    | grep '\.java$' | sort > "$WORK/expanded.txt"
  NE=$(wc -l < "$WORK/expanded.txt")
  echo "   expanded to whole package trees: $NC -> $NE files"
  sed 's/^/      tree: /' "$WORK/roots.txt"
  mv "$WORK/expanded.txt" "$WORK/compile.txt"
  NC=$NE
fi

# ---------------------------------------------------------------- 2. compile, module by module
# Order matters: a module must be compiled against the already-patched output of the modules it
# depends on, or it links against stale signatures.
MODULE_ORDER="javafx.base javafx.graphics javafx.controls javafx.fxml javafx.media javafx.web"
CP="$SDK/lib/javafx.base.jar:$SDK/lib/javafx.graphics.jar:$SDK/lib/javafx.controls.jar"
for extra in fxml media web; do
  [ -f "$SDK/lib/javafx.$extra.jar" ] && CP="$CP:$SDK/lib/javafx.$extra.jar"
done

mkdir -p "$WORK/out"
MODULES_TOUCHED=""
for m in $MODULE_ORDER; do
  grep "^modules/$m/" "$WORK/compile.txt" > "$WORK/f-$m.txt" 2>/dev/null || true
  [ -s "$WORK/f-$m.txt" ] || continue
  MODULES_TOUCHED="$MODULES_TOUCHED $m"
done

if [ -n "$MODULES_TOUCHED" ]; then
  echo
  echo "=== 2. compile (--release 17), modules:$MODULES_TOUCHED ==="
  # Pass 1 is a SEED, not a gate. Errors here are expected and tolerated, because a patch can create a
  # dependency that runs against the normal module direction: the profiler makes Scene (graphics)
  # reference VirtualFlow's counters (controls), which is backwards, so whichever module compiles first
  # cannot see the other's new symbols yet. Pass 1 gets whatever it can into the seed; pass 2 is where
  # zero errors is enforced.
  for m in $MODULES_TOUCHED; do
    SRCROOT="$REPO/modules/$m/src/main/java"
    mkdir -p "$WORK/out/$m" "$WORK/seed"
    sed "s#^modules/$m/src/main/java/##" "$WORK/f-$m.txt" > "$WORK/rel-$m.txt"
    ( cd "$SRCROOT" && "$JAVAC" --release 17 -g -nowarn \
        -cp "$WORK/seed:$CP" -d "$WORK/out/$m" @"$WORK/rel-$m.txt" ) 2> "$WORK/e1-$m.txt" || true
    E=$(grep -c 'error:' "$WORK/e1-$m.txt" || true)
    P=$(cd "$WORK/out/$m" && find . -name '*.class' | wc -l)
    echo "   $m: $(wc -l < "$WORK/f-$m.txt") files, seeded $P classes (pass-1 errors: $E, tolerated)"
    cp -a "$WORK/out/$m/." "$WORK/seed/" 2>/dev/null || true
  done
  # Pass 2: recompile each touched module against the FULL patched set. This is the gate - both the
  # binary-compatibility check and the place a reverse-direction dependency finally resolves. Zero
  # errors is mandatory here.
  echo "   --- pass 2: recompile each module against the full patched set (THE GATE) ---"
  for m in $MODULES_TOUCHED; do
    SRCROOT="$REPO/modules/$m/src/main/java"
    rm -rf "$WORK/out/$m"; mkdir -p "$WORK/out/$m"
    ( cd "$SRCROOT" && "$JAVAC" --release 17 -g -nowarn \
        -cp "$WORK/seed:$CP" -d "$WORK/out/$m" @"$WORK/rel-$m.txt" ) 2> "$WORK/e2-$m.txt" || true
    E=$(grep -c 'error:' "$WORK/e2-$m.txt" || true)
    echo "   $m: errors: $E"
    if [ "$E" != "0" ]; then grep 'error:' "$WORK/e2-$m.txt" | head -20; exit 1; fi
    cp -a "$WORK/out/$m/." "$WORK/seed/" 2>/dev/null || true
  done
fi

# ---------------------------------------------------------------- 3. the marker
mkdir -p "$WORK/marker/com/sun/javafx/css"
cat > "$WORK/marker/com/sun/javafx/css/EmbraceCssPatch.java" <<EOF
package com.sun.javafx.css;
/** Stamped by embrace/tools/build-sdk.sh so a running build can identify itself. */
public final class EmbraceCssPatch {
    public static final String VARIANT = "$LABEL";
    public static final String REF = "$SHA";
    public static final String BASE = "$BASE";
    private EmbraceCssPatch() {}
}
EOF
mkdir -p "$WORK/out/marker"
( cd "$WORK/marker" && "$JAVAC" --release 17 -g -d "$WORK/out/marker" com/sun/javafx/css/EmbraceCssPatch.java )

# ---------------------------------------------------------------- 4. assemble
echo
echo "=== 3. assemble ==="
rm -rf "$OUT"; cp -a "$SDK" "$OUT"

jar_for_module() { echo "$OUT/lib/$1.jar"; }

# Deletions first: remove the .class entries of any source file upstream deleted, so no stale class
# survives to be linked against.
if [ -s "$WORK/delete.txt" ]; then
  while read -r f; do
    m=$(echo "$f" | cut -d/ -f2)
    cls=$(echo "$f" | sed "s#^modules/$m/src/main/java/##; s#\.java\$##")
    J=$(jar_for_module "$m")
    # the class plus any nested/anonymous classes it produced
    unzip -l "$J" "$cls.class" "$cls\$*.class" 2>/dev/null | awk '{print $4}' | grep -E '\.class$' \
      | while read -r e; do zip -q -d "$J" "$e" >/dev/null 2>&1 || true; done
    echo "   deleted from $(basename "$J"): $cls (+ nested)"
  done < "$WORK/delete.txt"
fi

for m in $MODULES_TOUCHED; do
  J=$(jar_for_module "$m")
  ( cd "$WORK/out/$m" && find . -name '*.class' | sed 's#^\./##' | sort ) > "$WORK/added-$m.txt"
  while read -r e; do zip -q -d "$J" "$e" >/dev/null 2>&1 || true; done < "$WORK/added-$m.txt"
  ( cd "$WORK/out/$m" && zip -q -r "$J" . -i '*.class' )
  echo "   $(basename "$J"): replaced $(wc -l < "$WORK/added-$m.txt") classes"
done
JG=$(jar_for_module javafx.graphics)
( cd "$WORK/out/marker" && zip -q -r "$JG" . -i '*.class' )
echo "   $(basename "$JG"): marker stamped as '$LABEL'"

# ---------------------------------------------------------------- 5. verify
echo
"$(dirname "$0")/verify-sdk.sh" "$OUT" "$LABEL" "$WORK/delete.txt"

echo
echo "SDK READY: $OUT"
echo "   consume with: export JAVAFX_STATIC_SDK_PATH=$OUT"
