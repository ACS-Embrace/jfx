import sys
p = sys.argv[1]
s = open(p, encoding='utf-8').read()

def rep(old, new, n=1):
    global s
    c = s.count(old)
    assert c == n, "expected %d of %r, found %d" % (n, old[:70], c)
    s = s.replace(old, new, n)

# ---------------------------------------------------------------- attribution state
rep("""    public final void layout() {
        // layoutFlag can be accessed or changed during layout processing.
        // Hence we need to cache and reset it before performing layout.
        LayoutFlags flag = layoutFlag;
        setLayoutFlag(LayoutFlags.CLEAN);
        switch(flag) {
            case CLEAN:
                break;
            case NEEDS_LAYOUT:""",
"""    // ===== EMBRACE LAYOUT ATTRIBUTION ============================================
    // The layout pass is 30% of slow pulses and 65% of the worst stall (arm AD), and nobody
    // has looked inside it. This attributes layoutChildren() time PER CONTAINER CLASS, which
    // is the question that matters: which of our own containers is expensive.
    // Caveat: the time is INCLUSIVE of anything layoutChildren triggers. The recursion into
    // child Parents happens in the DIRTY_BRANCH loop below, outside this bracket, so nesting
    // should be minimal - but treat these as inclusive figures.
    static final java.util.HashMap<String, long[]> embLayByClass = new java.util.HashMap<>();
    static long embLayCalls, embLayChildrenCalls, embLayCleanSkips, embLayDirtyBranch, embLayChildrenNs;

    static String embLayTop(int top) {
        final java.util.List<java.util.Map.Entry<String, long[]>> es =
                new java.util.ArrayList<>(embLayByClass.entrySet());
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

    static String embLaySummary() {
        return "layCalls=" + embLayCalls
             + " layoutChildren=" + embLayChildrenCalls
             + " cleanSkips=" + embLayCleanSkips
             + " dirtyBranch=" + embLayDirtyBranch
             + " childrenNs=" + (embLayChildrenNs / 1000000L) + "ms"
             + " distinctClasses=" + embLayByClass.size();
    }
    // ===== END EMBRACE LAYOUT ATTRIBUTION ========================================

    public final void layout() {
        embLayCalls++;
        // layoutFlag can be accessed or changed during layout processing.
        // Hence we need to cache and reset it before performing layout.
        LayoutFlags flag = layoutFlag;
        setLayoutFlag(LayoutFlags.CLEAN);
        switch(flag) {
            case CLEAN:
                embLayCleanSkips++;
                break;
            case NEEDS_LAYOUT:""")

# ---------------------------------------------------------------- bracket layoutChildren
rep("""                performingLayout = true;
                layoutChildren();
                // Intended fall-through
            case DIRTY_BRANCH:""",
"""                performingLayout = true;
                embLayChildrenCalls++;
                final long embLay0 = System.nanoTime();
                layoutChildren();
                final long embLayDt = System.nanoTime() - embLay0;
                embLayChildrenNs += embLayDt;
                {
                    final String embCls = getClass().getSimpleName();
                    long[] embSlot = embLayByClass.get(embCls);
                    if (embSlot == null) {
                        embSlot = new long[2];
                        embLayByClass.put(embCls, embSlot);
                    }
                    embSlot[0] += embLayDt;
                    embSlot[1]++;
                }
                // Intended fall-through
            case DIRTY_BRANCH:
                embLayDirtyBranch++;""")

open(p, "w", encoding='utf-8').write(s)
print("   layout attribution applied")
