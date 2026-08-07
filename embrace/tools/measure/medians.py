import re, sys, statistics

# Each capture holds N passes of the same flow on one build. An operation therefore appears N times.
# Report MEDIAN with the observed min-max range, so a single unlucky pass cannot set the figure and
# the reader can see how wide the spread actually is. Repeats are the only defence against the
# device-state variance measured at up to 28% on identical code.

SLOW = re.compile(r'EMBRACE_PULSE2_SLOW #(\d+) pulse=(\d+)ms \|\| pre=(\d+)ms css=(\d+)ms '
                  r'layout=(\d+)ms post=(\d+)ms bounds=(\d+)ms WAIT=(\d+)ms sync=(\d+)ms release=(\d+)ms')
WHERE = re.compile(r"WHERE win='(.*?)' root=(\S+) focus=(\S+)")
CSSPASS = re.compile(r'nodesVisited=(\d+) cleanSkipped=(\d+) \|\| MATCHING reapplyCss=(\d+)/(\d+)ms '
                     r'\|\| APPLYING transitionToState=(\d+)/(\d+)ms')
SPLIT2 = re.compile(r'MATCH createStyleHelper=(\d+)/(\d+)ms EXCLUSIVE')
LAUNCH = re.compile(r'BuildIdentity')

NODE_TOL = 0.03
MIN_PULSE = 180


def parse(path):
    recs, cur, npass = [], None, 0
    for line in open(path, encoding='utf-8', errors='replace'):
        if LAUNCH.search(line):
            npass += 1
        m = SLOW.search(line)
        if m:
            cur = dict(p=npass, pulse=int(m.group(2)), css=int(m.group(4)), layout=int(m.group(5)),
                       focus='?', nodes=0, reapply=0, reapplyMs=0, applyMs=0, matchMs=0)
            recs.append(cur); continue
        if cur is None:
            continue
        m = WHERE.search(line)
        if m:
            cur['focus'] = m.group(3); continue
        m = CSSPASS.search(line)
        if m:
            cur['nodes'] = int(m.group(1)); cur['reapply'] = int(m.group(3))
            cur['reapplyMs'] = int(m.group(4)); cur['applyMs'] = int(m.group(6)); continue
        m = SPLIT2.search(line)
        if m:
            cur['matchMs'] = int(m.group(2))
    return recs, npass


def cluster(recs):
    """One cluster per distinct operation: same reapplyCss count, node count within tolerance."""
    live = [r for r in recs if r['reapply'] > 0 and r['pulse'] >= MIN_PULSE]
    live.sort(key=lambda r: (r['reapply'], r['nodes']))
    out = []
    for r in live:
        placed = False
        for c in out:
            if c[0]['reapply'] == r['reapply'] and \
               abs(c[0]['nodes'] - r['nodes']) <= max(2, c[0]['nodes'] * NODE_TOL):
                c.append(r); placed = True; break
        if not placed:
            out.append([r])
    return out


def med(c, f):
    return statistics.median([r[f] for r in c])


def s(ms):
    return "%.2fs" % (ms / 1000.0)


A, npA = parse(sys.argv[1]); nameA = sys.argv[2]
B, npB = parse(sys.argv[3]); nameB = sys.argv[4]
ca, cb = cluster(A), cluster(B)

print("=" * 122)
print("MEDIAN OF REPEATS:  %s (%d passes)  vs  %s (%d passes)" % (nameA, npA, nameB, npB))
print("=" * 122)
print("%-22s %-6s %-26s %-26s %s" % ("operation", "nodes", nameA + "  median [min-max] n",
                                     nameB + "  median [min-max] n", "delta of medians"))
print("-" * 122)

pairs = []
for x in sorted(ca, key=lambda c: -med(c, 'pulse')):
    match = None
    for y in cb:
        if y[0]['reapply'] == x[0]['reapply'] and \
           abs(y[0]['nodes'] - x[0]['nodes']) <= max(2, x[0]['nodes'] * NODE_TOL):
            match = y; break
    if match is None:
        continue
    pairs.append((x, match))
    mx, my = med(x, 'pulse'), med(match, 'pulse')
    print("%-22s %-6d %6.0fms %-7s [%5d-%-5d] %d  %6.0fms %-7s [%5d-%-5d] %d  %+d%%"
          % (x[0]['focus'][:22], x[0]['nodes'],
             mx, s(mx), min(r['pulse'] for r in x), max(r['pulse'] for r in x), len(x),
             my, s(my), min(r['pulse'] for r in match), max(r['pulse'] for r in match), len(match),
             round((my - mx) * 100.0 / mx)))

print("-" * 122)
for lbl, f in (("TOTAL freeze time", 'pulse'), ("  matching (incl)", 'reapplyMs'),
               ("  matching (excl)", 'matchMs'), ("  css bracket", 'css'),
               ("  layout", 'layout'), ("  applying", 'applyMs')):
    ta = sum(med(x, f) for x, y in pairs)
    tb = sum(med(y, f) for x, y in pairs)
    print("%-22s %-6s %6.0fms %-7s %18s %6.0fms %-7s %18s %+d%%"
          % (lbl, "", ta, s(ta), "", tb, s(tb), "", round((tb - ta) * 100.0 / ta) if ta else 0))
print("\n(%d operations matched; medians over %d and %d passes)" % (len(pairs), npA, npB))

print("\n--- spread on identical code, as a noise estimate ---")
for nm, cl, np_ in ((nameA, ca, npA), (nameB, cb, npB)):
    wide = [(c, (max(r['pulse'] for r in c) - min(r['pulse'] for r in c)) * 100.0 / med(c, 'pulse'))
            for c in cl if len(c) >= 2 and med(c, 'pulse') > 0]
    wide.sort(key=lambda t: -t[1])
    print("   %s: worst spreads (max-min as %% of median)" % nm)
    for c, w in wide[:5]:
        print("      %-22s nodes=%-6d median=%6.0fms  spread=%+d%%  values=%s"
              % (c[0]['focus'][:22], c[0]['nodes'], med(c, 'pulse'), round(w),
                 sorted(r['pulse'] for r in c)))
