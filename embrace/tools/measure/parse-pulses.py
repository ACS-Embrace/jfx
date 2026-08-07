import re, sys, collections

# Parses a device capture into one record per slow pulse, grouped by the pulse's own WHERE label.
# Run it on BOTH captures so arm AI and arm AK are read by identical code - yesterday's baselines
# were hand-read, and a hand-read baseline is exactly how the "different freeze each run" error got in.

path = sys.argv[1]
label = sys.argv[2] if len(sys.argv) > 2 else path

SLOW = re.compile(r'EMBRACE_PULSE2_SLOW #(\d+) pulse=(\d+)ms \|\| pre=(\d+)ms css=(\d+)ms '
                  r'layout=(\d+)ms post=(\d+)ms bounds=(\d+)ms WAIT=(\d+)ms sync=(\d+)ms release=(\d+)ms')
WHERE = re.compile(r'WHERE win=\'(.*?)\' root=(\S+) focus=(\S+)')
CSSPASS = re.compile(r'CSSPASS\(thisPulse\) nodesVisited=(\d+) cleanSkipped=(\d+) \|\| '
                     r'MATCHING reapplyCss=(\d+)/(\d+)ms \|\| APPLYING transitionToState=(\d+)/(\d+)ms')
SPLIT2 = re.compile(r'CSSSPLIT2\(thisPulse\) MATCH createStyleHelper=(\d+)/(\d+)ms EXCLUSIVE'
                    r'(?: \((\d+)us each\))? \[inCssPass=(\d+)ms outsideCssPass=(\d+)ms\]')
LAYCLS = re.compile(r'LAYOUT_BY_CLASS\(thisPulse\) (.*)$')
TS = re.compile(r'^(\d\d-\d\d \d\d:\d\d:\d\d\.\d+)')

recs = []
cur = None
for line in open(path, encoding='utf-8', errors='replace'):
    m = SLOW.search(line)
    if m:
        t = TS.search(line)
        cur = dict(n=int(m.group(1)), ts=t.group(1) if t else '?',
                   pulse=int(m.group(2)), pre=int(m.group(3)), css=int(m.group(4)),
                   layout=int(m.group(5)), post=int(m.group(6)), bounds=int(m.group(7)),
                   wait=int(m.group(8)), sync=int(m.group(9)), release=int(m.group(10)),
                   win='?', root='?', focus='?', nodes=0, reapply=0, reapplyMs=0,
                   apply=0, applyMs=0, match=0, matchMs=0, matchIn=0, matchOut=0, lay='')
        recs.append(cur)
        continue
    if cur is None:
        continue
    m = WHERE.search(line)
    if m:
        cur['win'], cur['root'], cur['focus'] = m.group(1), m.group(2), m.group(3); continue
    m = CSSPASS.search(line)
    if m:
        cur['nodes'] = int(m.group(1)); cur['reapply'] = int(m.group(3))
        cur['reapplyMs'] = int(m.group(4)); cur['apply'] = int(m.group(5))
        cur['applyMs'] = int(m.group(6)); continue
    m = SPLIT2.search(line)
    if m:
        cur['match'] = int(m.group(1)); cur['matchMs'] = int(m.group(2))
        cur['matchIn'] = int(m.group(4)); cur['matchOut'] = int(m.group(5)); continue
    m = LAYCLS.search(line)
    if m:
        cur['lay'] = m.group(1).strip()[:70]; continue

print("=" * 118)
print("CAPTURE: %s   slow pulses: %d   total slow time: %d ms"
      % (label, len(recs), sum(r['pulse'] for r in recs)))
print("=" * 118)

print("\n--- every slow pulse, biggest first ---")
print("%9s %7s %6s %7s %6s %6s | %6s %7s | %5s %7s | %-26s %s"
      % ("ts", "pulse", "css", "layout", "WAIT", "sync", "reapl", "applyMs", "match", "matchMs",
         "root", "focus"))
for r in sorted(recs, key=lambda x: -x['pulse'])[:28]:
    print("%9s %6dms %5dms %6dms %5dms %5dms | %6d %6dms | %5d %6dms | %-26s %s"
          % (r['ts'][6:], r['pulse'], r['css'], r['layout'], r['wait'], r['sync'],
             r['reapply'], r['applyMs'], r['match'], r['matchMs'], r['root'][:26], r['focus'][:22]))

print("\n--- grouped by WHERE signature (root/focus) ---")
g = collections.OrderedDict()
for r in recs:
    k = (r['root'], r['focus'])
    if k not in g:
        g[k] = []
    g[k].append(r)
print("%-26s %-22s %4s %8s %8s %8s %8s %8s"
      % ("root", "focus", "n", "sumPulse", "maxPulse", "sumCss", "sumLayout", "sumMatch"))
for k, v in sorted(g.items(), key=lambda kv: -sum(r['pulse'] for r in kv[1])):
    print("%-26s %-22s %4d %7dms %7dms %7dms %8dms %7dms"
          % (k[0][:26], k[1][:22], len(v), sum(r['pulse'] for r in v), max(r['pulse'] for r in v),
             sum(r['css'] for r in v), sum(r['layout'] for r in v), sum(r['matchMs'] for r in v)))

print("\n--- totals ---")
for f in ('pulse', 'css', 'layout', 'wait', 'sync', 'applyMs', 'matchMs'):
    print("   %-9s %8d ms" % (f, sum(r[f] for r in recs)))
print("   %-9s %8d" % ('reapply', sum(r['reapply'] for r in recs)))
print("   %-9s %8d" % ('match', sum(r['match'] for r in recs)))
