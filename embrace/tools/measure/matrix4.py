import re, sys, collections

# Four-arm table. Matches an operation across all four captures on its reapplyCss count, with a
# node-count tolerance (node counts drift a few nodes between runs, which the strict 3-tuple key
# rejects outright - fine for a pairwise delta, too strict for a 4-way table). Node counts are
# PRINTED so the reader can judge each row rather than trust the matcher.

SLOW = re.compile(r'EMBRACE_PULSE2_SLOW #(\d+) pulse=(\d+)ms \|\| pre=(\d+)ms css=(\d+)ms '
                  r'layout=(\d+)ms post=(\d+)ms bounds=(\d+)ms WAIT=(\d+)ms sync=(\d+)ms release=(\d+)ms')
WHERE = re.compile(r"WHERE win='(.*?)' root=(\S+) focus=(\S+)")
CSSPASS = re.compile(r'CSSPASS\(thisPulse\) nodesVisited=(\d+) cleanSkipped=(\d+) \|\| '
                     r'MATCHING reapplyCss=(\d+)/(\d+)ms \|\| APPLYING transitionToState=(\d+)/(\d+)ms')
SPLIT2 = re.compile(r'CSSSPLIT2\(thisPulse\) MATCH createStyleHelper=(\d+)/(\d+)ms EXCLUSIVE'
                    r'(?: \((\d+)us each\))? \[inCssPass=(\d+)ms outsideCssPass=(\d+)ms\]')

TOL = 0.03   # node-count tolerance for cross-arm matching


def parse(path):
    recs, cur = [], None
    for line in open(path, encoding='utf-8', errors='replace'):
        m = SLOW.search(line)
        if m:
            cur = dict(pulse=int(m.group(2)), css=int(m.group(4)), layout=int(m.group(5)),
                       focus='?', nodes=0, reapply=0, reapplyMs=0, apply=0, applyMs=0,
                       match=0, matchMs=0)
            recs.append(cur); continue
        if cur is None:
            continue
        m = WHERE.search(line)
        if m:
            cur['focus'] = m.group(3); continue
        m = CSSPASS.search(line)
        if m:
            cur['nodes'] = int(m.group(1)); cur['reapply'] = int(m.group(3))
            cur['reapplyMs'] = int(m.group(4)); cur['apply'] = int(m.group(5))
            cur['applyMs'] = int(m.group(6)); continue
        m = SPLIT2.search(line)
        if m:
            cur['match'] = int(m.group(1)); cur['matchMs'] = int(m.group(2)); continue
    return recs


names = []
arms = []
for i in range(1, len(sys.argv), 2):
    arms.append(parse(sys.argv[i])); names.append(sys.argv[i + 1])

base = arms[0]
# anchor rows on the baseline arm's biggest operations
anchors = sorted([r for r in base if r['reapply'] > 0 and r['pulse'] >= 180],
                 key=lambda r: -r['pulse'])


def find(recs, anchor):
    best, bestd = None, None
    for r in recs:
        if r['reapply'] != anchor['reapply']:
            continue
        if anchor['nodes'] and abs(r['nodes'] - anchor['nodes']) > max(2, anchor['nodes'] * TOL):
            continue
        d = abs(r['nodes'] - anchor['nodes'])
        if bestd is None or d < bestd:
            best, bestd = r, d
    return best


def s(ms):
    return "%.2fs" % (ms / 1000.0)


print("=" * 126)
print("FOUR-ARM TABLE   rows anchored on %s; matched on reapplyCss count with +/-%d%% node tolerance"
      % (names[0], int(TOL * 100)))
print("=" * 126)
hdr = "%-22s %-7s" % ("operation", "nodes")
for n in names:
    hdr += " %-16s" % n
print(hdr + "  vs %s" % names[0])
print("-" * 126)

rows = []
for a in anchors:
    vals = [find(arm, a) for arm in arms]
    if any(v is None for v in vals):
        continue
    rows.append((a, vals))
    line = "%-22s %-7s" % (a['focus'][:22], "/".join(str(v['nodes']) for v in vals)[:7])
    for v in vals:
        line += " %7dms %-7s" % (v['pulse'], s(v['pulse']))
    d = (vals[-1]['pulse'] - vals[0]['pulse']) * 100.0 / vals[0]['pulse']
    line += "  %+d%%" % round(d)
    print(line)

print("-" * 126)
for lbl, f in (("TOTAL freeze time", 'pulse'), ("  of which matching", 'matchMs'),
               ("  css bracket", 'css'), ("  layout", 'layout'), ("  applying", 'applyMs')):
    line = "%-22s %-7s" % (lbl, "")
    t0 = sum(v[f] for a, vals in rows for v in [vals[0]])
    for i in range(len(arms)):
        t = sum(vals[i][f] for a, vals in rows)
        line += " %7dms %-7s" % (t, s(t))
    tl = sum(vals[-1][f] for a, vals in rows)
    line += "  %+d%%" % round((tl - t0) * 100.0 / t0) if t0 else ""
    print(line)
print("\n(%d operations matched across all %d arms)" % (len(rows), len(arms)))

print("\n--- deltas between adjacent arms, on these same %d operations ---" % len(rows))
for i in range(len(arms) - 1):
    ta = sum(vals[i]['pulse'] for a, vals in rows)
    tb = sum(vals[i + 1]['pulse'] for a, vals in rows)
    ma = sum(vals[i]['matchMs'] for a, vals in rows)
    mb = sum(vals[i + 1]['matchMs'] for a, vals in rows)
    print("   %-8s -> %-8s  freeze %6dms -> %6dms (%+d%%)   matching %6dms -> %6dms (%+d%%)"
          % (names[i], names[i + 1], ta, tb, round((tb - ta) * 100.0 / ta),
             ma, mb, round((mb - ma) * 100.0 / ma) if ma else 0))
