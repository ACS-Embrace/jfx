import sys
p = sys.argv[1]
s = open(p, encoding='utf-8').read()

def rep(old, new, n=1):
    global s
    c = s.count(old)
    assert c == n, "expected %d of %r, found %d" % (n, old[:70], c)
    s = s.replace(old, new, n)

# --------------------------------------------------------- sync counters on Scene
rep("""    private static String embMs(long ns) { return (ns / 1000000L) + \"ms\"; }""",
"""    // EMBRACE sync attribution: synchronizeSceneNodes walks dirtyNodes calling syncPeer().
    // The dirty-node COUNT is the datum that matters alongside the time.
    static long embS_syncAllCalls, embS_syncAllNodes, embS_syncAllNs;
    static long embS_dirtyLoops, embS_dirtyNodes, embS_dirtyNs, embS_maxDirty;
    static final java.util.HashMap<String, long[]> embS_byClass = new java.util.HashMap<>();

    static String embSyncTop(int top) {
        final java.util.List<java.util.Map.Entry<String, long[]>> es =
                new java.util.ArrayList<>(embS_byClass.entrySet());
        es.sort((a, b) -> Long.compare(b.getValue()[0], a.getValue()[0]));
        final StringBuilder sb = new StringBuilder();
        for (int i = 0; i < es.size() && i < top; i++) {
            final java.util.Map.Entry<String, long[]> e = es.get(i);
            if (i > 0) sb.append(' ');
            sb.append(e.getKey()).append('=').append(e.getValue()[0] / 1000000L)
              .append("ms/").append(e.getValue()[1]);
        }
        return sb.toString();
    }

    private static String embMs(long ns) { return (ns / 1000000L) + "ms"; }""")

# --------------------------------------------------------- instrument synchronizeSceneNodes
rep("""            if (Scene.this.dirtyNodes == null) {
                // must do this recursively
                syncAll(getRoot());
                dirtyNodes = new Node[MIN_DIRTY_CAPACITY];

            } else {
                // This is not the first time this scene has been synchronized,
                // so we will only synchronize those nodes that need it
                for (int i = 0 ; i < dirtyNodesSize; ++i) {
                    Node node = dirtyNodes[i];
                    dirtyNodes[i] = null;
                    if (node.getScene() == Scene.this) {
                            node.syncPeer();
                        }
                    }
                dirtyNodesSize = 0;
            }""",
"""            if (Scene.this.dirtyNodes == null) {
                // must do this recursively
                embS_syncAllCalls++;
                final long embSA0 = System.nanoTime();
                embS_syncAllNodes += syncAll(getRoot());
                embS_syncAllNs += System.nanoTime() - embSA0;
                dirtyNodes = new Node[MIN_DIRTY_CAPACITY];

            } else {
                // This is not the first time this scene has been synchronized,
                // so we will only synchronize those nodes that need it
                embS_dirtyLoops++;
                embS_dirtyNodes += dirtyNodesSize;
                if (dirtyNodesSize > embS_maxDirty) embS_maxDirty = dirtyNodesSize;
                final long embDL0 = System.nanoTime();
                for (int i = 0 ; i < dirtyNodesSize; ++i) {
                    Node node = dirtyNodes[i];
                    dirtyNodes[i] = null;
                    if (node.getScene() == Scene.this) {
                            final long embN0 = System.nanoTime();
                            node.syncPeer();
                            final long embNDt = System.nanoTime() - embN0;
                            final String embC = node.getClass().getSimpleName();
                            long[] embSl = embS_byClass.get(embC);
                            if (embSl == null) { embSl = new long[2]; embS_byClass.put(embC, embSl); }
                            embSl[0] += embNDt;
                            embSl[1]++;
                        }
                    }
                embS_dirtyNs += System.nanoTime() - embDL0;
                dirtyNodesSize = 0;
            }""")

# --------------------------------------------------------- extend the slow-pulse report
rep("""                + " || biggest: css=" + embPct(embQ_cssT, t)
                + " layout=" + embPct(embQ_layoutT, t)
                + " WAIT=" + embPct(embQ_waitT, t)
                + " sync=" + embPct(embQ_syncT, t));
        System.err.flush();""",
"""                + " || biggest: css=" + embPct(embQ_cssT, t)
                + " layout=" + embPct(embQ_layoutT, t)
                + " WAIT=" + embPct(embQ_waitT, t)
                + " sync=" + embPct(embQ_syncT, t));
        System.err.println("   LAYOUT_BY_CLASS " + Parent.embLayTop(7));
        System.err.println("   LAYOUT_SUMMARY  " + Parent.embLaySummary());
        System.err.println("   SYNC  dirtyLoops=" + embS_dirtyLoops
                + " dirtyNodesTotal=" + embS_dirtyNodes
                + " maxDirtyInOnePulse=" + embS_maxDirty
                + " dirtyLoopTime=" + embMs(embS_dirtyNs)
                + " | syncAllCalls=" + embS_syncAllCalls
                + " syncAllNodes=" + embS_syncAllNodes
                + " syncAllTime=" + embMs(embS_syncAllNs));
        System.err.println("   SYNC_BY_CLASS " + embSyncTop(7));
        System.err.flush();""")

open(p, "w", encoding='utf-8').write(s)
print("   sync attribution + extended report applied")
