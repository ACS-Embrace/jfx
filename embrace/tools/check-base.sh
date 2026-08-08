#!/bin/bash
#
# check-base.sh - is this stock Gluon static SDK a valid base for our patches?
#
#   usage: check-base.sh <sdk-path> [base-tag]
#
# Answer it by BLOB HASH, not by version string. Two SDKs can carry the same version label and
# different Java; comparing against the blob git already has at the base tag settles it with no
# encoding or newline ambiguity.
#
# Run this BEFORE patching any SDK you have not patched before - a new platform, a new Gluon release, a
# machine you are not sure about. A mismatch here is the difference between a patch that applies and a
# build that fails SILENTLY.
#
# Real use (2026-08-08): run against the iOS SDK before the first iOS build. Every shared source file
# came back byte-identical to upstream 21+12, which turned "the Java is platform-independent, only the
# SDK differs" from an assumption into a fact.
#
# PERFORMANCE NOTE, learned the hard way: exactly TWO git invocations, no per-file calls. An earlier
# version ran `git cat-file -e` per file per candidate source root - up to 18,000 process launches - and
# hung for over ten minutes on a repo hosted on a Windows filesystem. Everything else is awk and join.
#
set -euo pipefail

SDK=${1:?usage: check-base.sh <sdk-path> [base-tag]}
BASE=${2:-${EMBRACE_BASE:-21+12}}
REPO=$(git rev-parse --show-toplevel)
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

[ -f "$SDK/src.zip" ] || { echo "!! no src.zip under $SDK - cannot verify a base without its sources" >&2; exit 1; }

echo "=== check-base ==="
echo "   sdk  : $SDK"
echo "   base : $BASE"

# ---- 1. every .java blob at the base, with its SHA. ONE git call. -------------------------------
# git ls-tree gives "<mode> blob <sha>\t<path>". Key each on "<module>/<package path>", which is how
# src.zip lays them out, so the platform source root (main, ios, android, ...) drops out of the key.
git -C "$REPO" ls-tree -r "$BASE" -- modules/ \
  | awk -F'\t' '$2 ~ /\.java$/ {split($1,a,/ /); print a[3]"\t"$2}' \
  | sed -E 's#\t(modules/([^/]+)/src/[^/]+/java/)#\t\2/#' \
  | awk -F'\t' '{print $2"\t"$1}' | sort > "$WORK/base.tsv"
NBASE=$(wc -l < "$WORK/base.tsv")
echo "   .java blobs at $BASE: $NBASE"
[ "$NBASE" != "0" ] || { echo "!! nothing found - is '$BASE' a real ref?" >&2; exit 1; }

# ---- 2. the SDK's sources, hashed. ONE git call. ------------------------------------------------
mkdir -p "$WORK/src"
unzip -q "$SDK/src.zip" -d "$WORK/src"
find "$WORK/src" -name '*.java' | sort > "$WORK/files.txt"
NSDK=$(wc -l < "$WORK/files.txt")
git -C "$REPO" hash-object --stdin-paths < "$WORK/files.txt" > "$WORK/sha.txt"
paste -d'\t' <(sed "s#^$WORK/src/##" "$WORK/files.txt") "$WORK/sha.txt" | sort > "$WORK/sdk.tsv"
echo "   .java in src.zip    : $NSDK"

# ---- 3. compare ---------------------------------------------------------------------------------
# A package path can exist under SEVERAL source roots (javafx.web keeps per-platform copies of the same
# class), so one key can join to more than one base blob. Group by key and treat it as identical if ANY
# of them matches - otherwise the extra rows manufacture differences that are not real.
join -t$'\t' "$WORK/sdk.tsv" "$WORK/base.tsv" > "$WORK/both.tsv" || true
awk -F'\t' '{seen[$1]=1; if ($2==$3) ok[$1]=1}
            END {for (k in seen) if (k in ok) print k > "'"$WORK"'/same.txt"; else print k > "'"$WORK"'/diff.txt"}' \
    "$WORK/both.tsv"
touch "$WORK/same.txt" "$WORK/diff.txt"
sort -o "$WORK/diff.txt" "$WORK/diff.txt"
join -t$'\t' -v1 "$WORK/sdk.tsv" "$WORK/base.tsv" | cut -f1 | sort -u > "$WORK/only-sdk.txt" || true

SAME=$(wc -l < "$WORK/same.txt"); DIFFC=$(wc -l < "$WORK/diff.txt"); ONLY=$(wc -l < "$WORK/only-sdk.txt")
echo
echo "   identical to $BASE   : $SAME"
echo "   DIFFERENT            : $DIFFC"
echo "   only in the SDK      : $ONLY"
if [ "$DIFFC" != "0" ]; then
  echo "   --- differing files, by module ---"
  sed 's#/.*##' "$WORK/diff.txt" | sort | uniq -c | sed 's/^/     /'
  echo "   --- first 10 ---"
  head -10 "$WORK/diff.txt" | sed 's/^/     /'
fi
if [ "$ONLY" != "0" ]; then
  echo "   --- in src.zip but not at $BASE, by module (generated or platform-only) ---"
  sed 's#/.*##' "$WORK/only-sdk.txt" | sort | uniq -c | sed 's/^/     /'
fi

# THE decision. A difference only matters if it lands on a file this release touches; anything else is
# Gluon's own platform work and none of our business.
git -C "$REPO" diff --name-only "$BASE"..embrace/release -- 'modules/*/src/main/java/**/*.java' 2>/dev/null \
  | sed -E 's#^modules/([^/]+)/src/[^/]+/java/#\1/#' | sort -u > "$WORK/touched.txt" || true
comm -12 "$WORK/diff.txt" "$WORK/touched.txt" > "$WORK/collide.txt" || true
NC=$(wc -l < "$WORK/collide.txt")

echo
if [ "$NC" != "0" ]; then
  echo "   NOT A CLEAN BASE: $NC file(s) BOTH differ from $BASE AND are touched by embrace/release:"
  sed 's/^/     /' "$WORK/collide.txt"
  echo "   Patching this SDK risks a build that fails silently rather than loudly. Stop here."
  exit 1
elif [ "$DIFFC" = "0" ]; then
  echo "   VALID BASE: every source file present at $BASE matches byte for byte."
  exit 0
else
  echo "   VALID BASE FOR THESE PATCHES: $DIFFC file(s) differ from $BASE, but NONE of them is touched"
  echo "   by embrace/release, so the patches apply unchanged."
  echo "   (Differences outside our patch set are Gluon's own platform builds - see the module list above.)"
  exit 0
fi
