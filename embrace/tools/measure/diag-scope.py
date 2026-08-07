import re, sys

# Two questions the user raised:
#  (a) can SERVER/network time leak into our numbers? The profiler brackets Scene.pulse() on the FX
#      thread. If the FX thread were blocking on the server, that time would land in the pulse but
#      OUTSIDE every phase bracket, i.e. it would show up as `unaccounted`. So: how big is
#      unaccounted, and is any of it correlated with the big freezes?
#  (b) the large-table screen loads in visible STAGES. A timeline of slow pulses, with the GAP since
#      the previous one ended, separates FX-thread blocking (the pulse) from waiting (the gap, where
#      the FX thread is idle and the server round trip happens).

SLOW = re.compile(r'EMBRACE_PULSE2_SLOW #(\d+) pulse=(\d+)ms \|\| pre=(\d+)ms css=(\d+)ms '
                  r'layout=(\d+)ms post=(\d+)ms bounds=(\d+)ms WAIT=(\d+)ms sync=(\d+)ms '
                  r'release=(\d+)ms unaccounted=(-?\d+)ms')
WHERE = re.compile(r"WHERE win='(.*?)' root=(\S+) focus=(\S+)")
CSSPASS = re.compile(r'nodesVisited=(\d+) cleanSkipped=(\d+) \|\| MATCHING reapplyCss=(\d+)/(\d+)ms')
TS = re.compile(r'^\d\d-\d\d (\d\d):(\d\d):(\d\d)\.(\d+)')

path, label = sys.argv[1], sys.argv[2]
recs, cur = [], None
for line in open(path, encoding='utf-8', errors='replace'):
    m = SLOW.search(line)
    if m:
        t = TS.search(line)
        ms = 0
        if t:
            ms = (int(t.group(1)) * 3600 + int(t.group(2)) * 60 + int(t.group(3))) * 1000 + int(t.group(4))
        cur = dict(t=ms, hhmmss="%s:%s:%s" % (t.group(1), t.group(2), t.group(3)) if t else '?',
                   pulse=int(m.group(2)), css=int(m.group(4)), layout=int(m.group(5)),
                   wait=int(m.group(8)), sync=int(m.group(9)), unacc=int(m.group(11)),
                   focus='?', nodes=0, reapply=0)
        recs.append(cur); continue
    if cur is None:
        continue
    m = WHERE.search(line)
    if m:
        cur['focus'] = m.group(3); continue
    m = CSSPASS.search(line)
    if m:
        cur['nodes'] = int(m.group(1)); cur['reapply'] = int(m.group(3))

print("=" * 108)
print("SCOPE DIAGNOSTIC: %s" % label)
print("=" * 108)

tot = sum(r['pulse'] for r in recs)
ua = sum(abs(r['unacc']) for r in recs)
print("\n(a) CAN SERVER TIME LEAK IN?")
print("    total slow-pulse time      : %d ms" % tot)
print("    total |unaccounted|        : %d ms  (%.2f%% of pulse time)" % (ua, ua * 100.0 / tot if tot else 0))
print("    worst single unaccounted   : %d ms" % max((abs(r['unacc']) for r in recs), default=0))
print("    pulses with |unacc| > 50ms : %d of %d" % (sum(1 for r in recs if abs(r['unacc']) > 50), len(recs)))
print("    -> the phase brackets (css/layout/bounds/WAIT/sync/release) account for essentially all")
print("       pulse time. FX-thread time spent blocking on anything outside those phases would")
print("       appear here. Server work happens on the command thread, so it cannot be inside a pulse.")
print("    NOTE: `WAIT` brackets peer.waitForRenderingToComplete/waitForSynchronization, which block")
print("          on the RENDER thread, not the network. Total WAIT: %d ms (%.0f%%)"
      % (sum(r['wait'] for r in recs), sum(r['wait'] for r in recs) * 100.0 / tot if tot else 0))

print("\n(b) TIMELINE - pulse = FX thread BLOCKED; gap = FX thread idle (server round trips live here)")
print("    %-9s %8s %8s %8s %8s %7s %-6s %s"
      % ("clock", "gap", "PULSE", "css", "layout", "nodes", "reapl", "focus"))
prev_end = None
for r in recs:
    if r['pulse'] < 180:
        continue
    gap = "" if prev_end is None else "%dms" % max(0, r['t'] - prev_end)
    print("    %-9s %8s %7dms %7dms %7dms %7d %-6d %s"
          % (r['hhmmss'], gap, r['pulse'], r['css'], r['layout'], r['nodes'], r['reapply'],
             r['focus'][:24]))
    prev_end = r['t'] + r['pulse']
