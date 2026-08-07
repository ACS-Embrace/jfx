import sys
p = sys.argv[1]
s = open(p, encoding='utf-8').read()

def rep(old, new, n=1):
    global s
    c = s.count(old)
    assert c == n, "expected %d of %r, found %d" % (n, old[:70], c)
    s = s.replace(old, new, n)

# ---------------------------------------------------------------- counters
rep("public class VirtualFlow<T extends IndexedCell> extends Region {",
"""public class VirtualFlow<T extends IndexedCell> extends Region {

    // ===== EMBRACE VIRTUALFLOW INSTRUMENT ========================================
    // Measured: layoutChildren ~4.9 s for 74 realized cells (~66 ms each), and that is
    // 99.4% of RefreshableVirtualFlow's cost, which is 79% of all layout, which is 99% of
    // the worst pulse. This finds what inside VirtualFlow spends it.
    // Critical suspects: getCellLength(int) and getOrCreateCellSize() REALIZE A CELL just to
    // measure it whenever getFixedCellSize() <= 0. The app sets a fixed cell size but
    // ColumnSpanningTreeTable notes it "messes with this during layout", so the flag state is
    // reported on every slow pass.
    static long embV_getCell, embV_getCellNs, embV_setIdx, embV_setIdxNs,
                embV_size, embV_sizeNs, embV_sizeRealize, embV_recalc, embV_recalcNs,
                embV_resize, embV_resizeNs, embV_pos, embV_posNs,
                embV_pile, embV_pileNs, embV_release, embV_releaseNs,
                embV_lc, embV_slow;

    private void embVReport(long totalNs) {
        embV_slow++;
        System.err.println("EMBRACE_VF #" + embV_slow + " layoutChildren=" + (totalNs / 1000000L) + "ms"
                + " || fixedEnabled=" + fixedCellSizeEnabled
                + " fixedSize=" + getFixedCellSize()
                + " cellCount=" + getCellCount()
                + " cells=" + cells.size()
                + " pileSize=" + pile.size()
                + " || getCell=" + embV_getCell + "/" + (embV_getCellNs / 1000000L) + "ms"
                + " setCellIndex=" + embV_setIdx + "/" + (embV_setIdxNs / 1000000L) + "ms"
                + " getOrCreateCellSize=" + embV_size + "/" + (embV_sizeNs / 1000000L) + "ms"
                + " (REALIZED=" + embV_sizeRealize + ")"
                + " recalcEstSize=" + embV_recalc + "/" + (embV_recalcNs / 1000000L) + "ms"
                + " resizeCell=" + embV_resize + "/" + (embV_resizeNs / 1000000L) + "ms"
                + " positionCell=" + embV_pos + "/" + (embV_posNs / 1000000L) + "ms"
                + " addAllToPile=" + embV_pile + "/" + (embV_pileNs / 1000000L) + "ms"
                + " releaseCell=" + embV_release + "/" + (embV_releaseNs / 1000000L) + "ms");
        System.err.flush();
    }
    // ===== END EMBRACE VIRTUALFLOW INSTRUMENT ====================================
""")

# ---------------------------------------------------------------- wrap layoutChildren
rep("    @Override protected void layoutChildren() {",
"""    @Override protected void layoutChildren() {
        final long embLC0 = System.nanoTime();
        try {
            embLayoutChildrenImpl();
        } finally {
            final long dt = System.nanoTime() - embLC0;
            embV_lc++;
            if (dt > 100L * 1000000L) embVReport(dt);
        }
    }

    private void embLayoutChildrenImpl() {""")

# ---------------------------------------------------------------- wrap the helpers
def wrap(sig, impl_name, counter, timer, extra_pre="", extra_post=""):
    global s
    assert s.count(sig) == 1, "sig not unique: %r (%d)" % (sig, s.count(sig))
    # build wrapper: keep original signature, delegate to renamed impl
    # derive call args from the signature
    inner = sig[sig.index('(')+1:sig.rindex(')')]
    args = []
    if inner.strip():
        for part in inner.split(','):
            args.append(part.strip().split()[-1])
    call = "%s(%s)" % (impl_name, ", ".join(args))
    ret = "return " if (' void ' not in sig) else ""
    head = sig[:sig.index('(')]
    # rename modifier to private for the impl, keep return type
    words = head.split()
    rtype = words[-2] if len(words) >= 2 else "void"
    newsig = sig.replace(head.split()[-1], impl_name, 1)
    wrapper = (sig + "\n"
        + "        " + counter + "++;\n"
        + extra_pre
        + "        final long embW0 = System.nanoTime();\n"
        + "        try {\n"
        + "            " + ret + call + ";\n"
        + "        } finally {\n"
        + "            " + timer + " += System.nanoTime() - embW0;\n"
        + extra_post
        + "        }\n"
        + "    }\n\n"
        + "    private " + newsig[newsig.index(rtype):] if False else "")
    # simpler: construct explicitly below
    return None

# explicit wrappers (clearer than generating)
rep("    public T getCell(int index) {",
"""    public T getCell(int index) {
        embV_getCell++;
        final long w0 = System.nanoTime();
        try {
            return embGetCellImpl(index);
        } finally {
            embV_getCellNs += System.nanoTime() - w0;
        }
    }

    private T embGetCellImpl(int index) {""")

rep("    protected void setCellIndex(T cell, int index) {",
"""    protected void setCellIndex(T cell, int index) {
        embV_setIdx++;
        final long w0 = System.nanoTime();
        try {
            embSetCellIndexImpl(cell, index);
        } finally {
            embV_setIdxNs += System.nanoTime() - w0;
        }
    }

    private void embSetCellIndexImpl(T cell, int index) {""")

rep("    private double getOrCreateCellSize (int idx, boolean create) {",
"""    private double getOrCreateCellSize (int idx, boolean create) {
        embV_size++;
        if (create && getFixedCellSize() <= 0) embV_sizeRealize++;
        final long w0 = System.nanoTime();
        try {
            return embGetOrCreateCellSizeImpl(idx, create);
        } finally {
            embV_sizeNs += System.nanoTime() - w0;
        }
    }

    private double embGetOrCreateCellSizeImpl(int idx, boolean create) {""")

rep("    private void recalculateAndImproveEstimatedSize(int improve, int oldIndex, double oldOffset) {",
"""    private void recalculateAndImproveEstimatedSize(int improve, int oldIndex, double oldOffset) {
        embV_recalc++;
        final long w0 = System.nanoTime();
        try {
            embRecalcImpl(improve, oldIndex, oldOffset);
        } finally {
            embV_recalcNs += System.nanoTime() - w0;
        }
    }

    private void embRecalcImpl(int improve, int oldIndex, double oldOffset) {""")

rep("    protected void resizeCell(T cell) {",
"""    protected void resizeCell(T cell) {
        embV_resize++;
        final long w0 = System.nanoTime();
        try {
            embResizeCellImpl(cell);
        } finally {
            embV_resizeNs += System.nanoTime() - w0;
        }
    }

    private void embResizeCellImpl(T cell) {""")

rep("    private void positionCell(T cell, double position) {",
"""    private void positionCell(T cell, double position) {
        embV_pos++;
        final long w0 = System.nanoTime();
        try {
            embPositionCellImpl(cell, position);
        } finally {
            embV_posNs += System.nanoTime() - w0;
        }
    }

    private void embPositionCellImpl(T cell, double position) {""")

rep("    protected void addAllToPile() {",
"""    protected void addAllToPile() {
        embV_pile++;
        final long w0 = System.nanoTime();
        try {
            embAddAllToPileImpl();
        } finally {
            embV_pileNs += System.nanoTime() - w0;
        }
    }

    private void embAddAllToPileImpl() {""")

rep("    private void releaseCell(T cell) {",
"""    private void releaseCell(T cell) {
        embV_release++;
        final long w0 = System.nanoTime();
        try {
            embReleaseCellImpl(cell);
        } finally {
            embV_releaseNs += System.nanoTime() - w0;
        }
    }

    private void embReleaseCellImpl(T cell) {""")

open(p, "w", encoding='utf-8').write(s)
print("   VirtualFlow instrumented: layoutChildren wrapper + 8 helper wrappers")
