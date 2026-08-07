import re, sys, collections

# Pairs captures on (reapplyCss count, nodesVisited, transitionToState count).
# All three are determined by the scene graph the operation touches, NONE by how long anything
# took. So an operation only pairs when the same nodes were provably processed, which makes the
# comparison immune to:
#   - extra or missing operations in one run (they simply do not match)
#   - different slow-pulse counts (index drift)
#   - which operation happened to be slowest (the 08-06 audit's error)
# A pair that fails the key is REPORTED, not silently dropped.

SLOW = re.compile(r'EMBRACE_PULSE2_SLOW #(\d+) pulse=(\d+)ms \|\| pre=(\d+)ms css=(\d+)ms '
                  r'layout=(\d+)ms post=(\d+)ms bounds=(\d+)ms WAIT=(\d+)ms sync=(\d+)ms release=(\d+)ms')
WHERE = re.compile(r"WHERE win='(.*?)' root=(\S+) focus=(\S+)")
CSSPASS = re.compile(r'CSSPASS\(thisPulse\) nodesVisited=(\d+) cleanSkipped=(\d+) \|\| '
                     r'MATCHING reapplyCss=(\d+)/(\d+)ms \|\| APPLYING transitionToState=(\d+)/(\d+)ms')
SPLIT2 = re.compile(r'CSSSPLIT2\(thisPulse\) MATCH createStyleHelper=(\d+)/(\d+)ms EXCLUSIVE'
                    r'(?: \((\d+)us each\))? \[inCssPass=(\d+)ms outsideCssPass=(\d+)ms\]')
TS = re.compile(r'^(\d\d-\d\d \d\d:\d\d:\d\d\.\d+)')


def parse(path):
    recs, cur = [], None
    for line in open(path, encoding='utf-8', errors='replace'):
        m = SLOW.search(line)
        if m:
            t = TS.search(line)
            cur = dict(ts=t.group(1)[6:] if t else '?', pulse=int(m.group(2)), css=int(m.group(4)),
                       layout=int(m.group(5)), wait=int(m.group(8)), root='?', focus='?', nodes=0,
                       reapply=0, reapplyMs=0, apply=0, applyMs=0, match=0, matchMs=0, matchIn=0)
            recs.append(cur); continue
        if cur is None:
            continue
        m = WHERE.search(line)
        if m:
            cur['root'], cur['focus'] = m.group(2), m.group(3); continue
        m = CSSPASS.search(line)
        if m:
            cur['nodes'] = int(m.group(1)); cur['reapply'] = int(m.group(3))
            cur['reapplyMs'] = int(m.group(4)); cur['apply'] = int(m.group(5))
            cur['applyMs'] = int(m.group(6)); continue
        m = SPLIT2.search(line)
        if m:
            cur['match'] = int(m.group(1)); cur['matchMs'] = int(m.group(2))
            cur['matchIn'] = int(m.group(4)); continue
    return recs


def pct(new, old):
    return ("%+d%%" % round((new - old) * 100.0 / old)) if old else "n/a"


def key(r):
    return (r['reapply'], r['nodes'], r['apply'])


def index(recs, minpulse=150):
    g = collections.defaultdict(list)
    for r in recs:
        if r['reapply'] > 0 and r['pulse'] >= minpulse:
            g[key(r)].append(r)
    return g


def compare(a, b, na, nb):
    ga, gb = index(a), index(b)
    pairs = []
    for k in sorted(set(ga) & set(gb), key=lambda k: -max(r['pulse'] for r in ga[k])):
        xs = sorted(ga[k], key=lambda r: -r['pulse'])
        ys = sorted(gb[k], key=lambda r: -r['pulse'])
        for x, y in zip(xs, ys):
            pairs.append((k, x, y))

    print("=" * 112)
    print("  %s  vs  %s      key = (reapplyCss, nodesVisited, transitionToState)" % (na, nb))
    print("=" * 112)
    print("%-22s %-6s %-19s %-19s %-19s %s"
          % ("operation", "nodes", "PULSE", "matching(incl)", "css bracket", "layout"))
    print("-" * 112)
    for k, x, y in pairs:
        print("%-22s %-6d %6d->%-6d %5s %6d->%-6d %5s %6d->%-6d %5s %6d->%-6d %5s"
              % (y['focus'][:22], k[1],
                 x['pulse'], y['pulse'], pct(y['pulse'], x['pulse']),
                 x['reapplyMs'], y['reapplyMs'], pct(y['reapplyMs'], x['reapplyMs']),
                 x['css'], y['css'], pct(y['css'], x['css']),
                 x['layout'], y['layout'], pct(y['layout'], x['layout'])))
    print("-" * 112)
    tot = {}
    for f in ('pulse', 'reapplyMs', 'css', 'layout', 'applyMs', 'matchMs'):
        tot[f] = (sum(x[f] for k, x, y in pairs), sum(y[f] for k, x, y in pairs))
    print("%-22s %-6s %6d->%-6d %5s %6d->%-6d %5s %6d->%-6d %5s %6d->%-6d %5s"
          % ("TOTAL (%d ops)" % len(pairs), "",
             tot['pulse'][0], tot['pulse'][1], pct(*reversed(tot['pulse'])),
             tot['reapplyMs'][0], tot['reapplyMs'][1], pct(*reversed(tot['reapplyMs'])),
             tot['css'][0], tot['css'][1], pct(*reversed(tot['css'])),
             tot['layout'][0], tot['layout'][1], pct(*reversed(tot['layout']))))
    if tot['matchMs'][0] and tot['matchMs'][1]:
        print("   EXCLUSIVE matching (createStyleHelper): %d -> %d ms  %s"
              % (tot['matchMs'][0], tot['matchMs'][1], pct(*reversed(tot['matchMs']))))
    print("   applying (transitionToState): %d -> %d ms  %s"
          % (tot['applyMs'][0], tot['applyMs'][1], pct(*reversed(tot['applyMs']))))

    only_a = sorted([r for k in set(ga) - set(gb) for r in ga[k]], key=lambda r: -r['pulse'])
    only_b = sorted([r for k in set(gb) - set(ga) for r in gb[k]], key=lambda r: -r['pulse'])
    print("\n   UNPAIRED (operation absent or differently-shaped in the other run):")
    for lbl, lst in ((na, only_a), (nb, only_b)):
        for r in lst[:6]:
            print("     %-7s %6dms reapl=%-5d nodes=%-6d css=%-6d layout=%-6d %s"
                  % (lbl, r['pulse'], r['reapply'], r['nodes'], r['css'], r['layout'], r['focus'][:20]))
    return pairs


caps = []
for i in range(1, len(sys.argv), 2):
    caps.append((sys.argv[i], sys.argv[i + 1]))
recs = [(parse(p), n) for p, n in caps]
for (ra, na) in recs:
    print("\n### %s: %d slow pulses, %d ms total slow time" % (na, len(ra), sum(r['pulse'] for r in ra)))
for i in range(len(recs) - 1):
    print()
    compare(recs[i][0], recs[i + 1][0], recs[i][1], recs[i + 1][1])
if len(recs) > 2:
    print("\n\n########## END TO END: %s vs %s ##########" % (recs[0][1], recs[-1][1]))
    compare(recs[0][0], recs[-1][0], recs[0][1], recs[-1][1])
