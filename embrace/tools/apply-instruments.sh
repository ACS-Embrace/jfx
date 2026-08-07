#!/bin/bash
#
# apply-instruments.sh - build the `embrace/profiler` branch's source changes.
#
# This is how the profiler branch was made, kept so the branch is reproducible rather than a pile of
# edits nobody can re-derive. Run it on a clean checkout of `embrace/base`, then commit the result.
#
#   usage: apply-instruments.sh          (run from anywhere inside the repo)
#
# ORDER MATTERS. Several of these scripts anchor on text that an earlier one inserted, and each one
# asserts its anchor matches, so a wrong order fails loudly rather than producing a half-instrumented
# build. Do not reorder without reading the asserts.
#
# NOT included: build-clean-fix.py. That is the RefList *fix*, a shippable patch, and it belongs on
# embrace/release. The profiler must never ship, so the two are kept strictly apart.
#
set -euo pipefail

REPO=$(git rev-parse --show-toplevel)
G="$REPO/modules/javafx.graphics/src/main/java/javafx"
C="$REPO/modules/javafx.controls/src/main/java/javafx"
I="$REPO/embrace/tools/instruments"

SCENE="$G/scene/Scene.java"
PARENT="$G/scene/Parent.java"
NODE="$G/scene/Node.java"
VFLOW="$C/scene/control/skin/VirtualFlow.java"

for f in "$SCENE" "$PARENT" "$NODE" "$VFLOW"; do
  [ -f "$f" ] || { echo "!! missing $f" >&2; exit 1; }
done

run() {
  local py=$1; shift
  cp "$I/$py" /tmp/emb_instr.py
  sed -i 's/\r$//' /tmp/emb_instr.py
  python3 /tmp/emb_instr.py "$@"
}

echo "=== applying the profiler instrument stack ==="
run build-other-split.py "$SCENE"          # whole-pulse split: pre/css/layout/post/bounds/wait/sync
run build-layout-attr.py "$PARENT"         # layout time attributed per node class
run build-sync-attr.py   "$SCENE"          # synchronisation attributed per node class
run build-vf-instr.py    "$VFLOW"          # VirtualFlow cell realization and sizing
run build-continuous.py  "$PARENT" parent  # per-pulse deltas instead of cumulative counters
run build-continuous.py  "$VFLOW"  vflow
run build-continuous.py  "$SCENE"  scene   # + self-labelling, so a freeze names what is on screen
run build-csssplit.py    "$NODE"   node    # selector matching vs style application
run build-csssplit.py    "$SCENE"  scene
run build-ak-extra.py    "$NODE"   node    # EXCLUSIVE matching timer + a valid percentage denominator
run build-ak-extra.py    "$SCENE"  scene

echo
echo "=== sanity ==="
echo "   Node embC_ counters      : $(grep -c 'embC_' "$NODE")"
echo "   Scene CSSPASS/CSSSPLIT2  : $(grep -c 'CSSPASS\|CSSSPLIT2' "$SCENE")"
echo "   Parent embLay            : $(grep -c 'embLay' "$PARENT")"
echo "   VirtualFlow embV         : $(grep -c 'embV' "$VFLOW")"
echo "   StyleManager untouched   : $(grep -c 'IdentityHashMap' "$REPO/modules/javafx.graphics/src/main/java/com/sun/javafx/css/StyleManager.java") (want 0 - the RefList fix is NOT part of the profiler)"
echo
echo "Now: git add -u && git commit"
