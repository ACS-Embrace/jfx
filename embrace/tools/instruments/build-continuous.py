import sys
# Upgrades the existing instruments into a CONTINUOUS, SELF-LABELLING profiler:
#   1. per-pulse DELTAS instead of cumulative totals (the bug that caused the 92ms average error)
#   2. every slow pulse reported, not just the worst
#   3. each report labels itself with the window title + scene root, so freezes tie to actions
#      without the user having to narrate timings
target = sys.argv[1]
which = sys.argv[2]
s = open(target, encoding='utf-8').read()

def rep(old, new, n=1):
    global s
    c = s.count(old)
    assert c == n, "expected %d of %r, found %d" % (n, old[:70], c)
    s = s.replace(old, new, n)

if which == 'parent':
    # add a reset so each pulse reports only ITS OWN layout attribution
    rep("    static String embLayTop(int top) {",
"""    static void embLayReset() {
        embLayByClass.clear();
        embLayCalls = 0; embLayChildrenCalls = 0; embLayCleanSkips = 0;
        embLayDirtyBranch = 0; embLayChildrenNs = 0;
    }

    static String embLayTop(int top) {""")

elif which == 'vflow':
    # make the counters visible to Scene so it can snapshot/delta them per pulse
    rep("    static long embV_getCell, embV_getCellNs, embV_setIdx, embV_setIdxNs,",
        "    public static long embV_getCell, embV_getCellNs, embV_setIdx, embV_setIdxNs,")
    rep("                embV_size, embV_sizeNs, embV_sizeRealize, embV_recalc, embV_recalcNs,",
        "                embV_size, embV_sizeNs, embV_sizeRealize, embV_recalc, embV_recalcNs,")
    # expose live state for labelling
    rep("    private void embVReport(long totalNs) {",
"""    public static int embVCellCount = -1, embVCells = -1, embVPile = -1;
    public static boolean embVFixed = false;
    public static double embVFixedSize = -1;

    private void embVSnapshotState() {
        embVCellCount = getCellCount();
        embVCells = cells.size();
        embVPile = pile.size();
        embVFixed = fixedCellSizeEnabled;
        embVFixedSize = getFixedCellSize();
    }

    private void embVReport(long totalNs) {
        embVSnapshotState();""")

elif which == 'scene':
    # per-pulse deltas + self-labelling + continuous reporting
    rep("    static final long EMBQ_SLOW_NS = 200L * 1000000L;",
"""    static final long EMBQ_SLOW_NS = 150L * 1000000L;   // continuous: report every slow pulse
    // snapshots taken at pulse start so each report shows only THAT pulse's work
    static long embQ_vGetCell0, embQ_vGetCellNs0, embQ_vSetIdx0, embQ_vSetIdxNs0,
                embQ_vSize0, embQ_vSizeNs0, embQ_vRealize0, embQ_vRecalc0, embQ_vRecalcNs0;

    /** The scene whose pulse is currently running, captured so the static report can label itself. */
    static Scene embQScene;

    /** Labels the pulse with what is on screen, so freezes tie to user actions. */
    private static String embWhere() {
        try {
            final Scene sc = embQScene;
            if (sc == null) return "win=?";
            final javafx.stage.Window w = sc.getWindow();
            String title = "?";
            if (w instanceof javafx.stage.Stage) {
                final String t = ((javafx.stage.Stage) w).getTitle();
                if (t != null && !t.isEmpty()) title = t;
            }
            final javafx.scene.Parent r = sc.getRoot();
            return "win='" + title + "' root=" + (r == null ? "null" : r.getClass().getSimpleName())
                 + " focus=" + (sc.getFocusOwner() == null ? "none" : sc.getFocusOwner().getClass().getSimpleName());
        } catch (Throwable t) {
            return "win=?";
        }
    }""")

    # snapshot at pulse start, and reset Parent's map so attribution is per-pulse
    rep("""            embQ_startNs = System.nanoTime();
            embQ_preT = 0; embQ_cssT = 0; embQ_layoutT = 0; embQ_postT = 0;
            embQ_boundsT = 0; embQ_waitT = 0; embQ_syncT = 0; embQ_releaseT = 0;""",
"""            embQ_startNs = System.nanoTime();
            embQ_preT = 0; embQ_cssT = 0; embQ_layoutT = 0; embQ_postT = 0;
            embQ_boundsT = 0; embQ_waitT = 0; embQ_syncT = 0; embQ_releaseT = 0;
            embQScene = Scene.this;
            Parent.embLayReset();
            embQ_vGetCell0 = javafx.scene.control.skin.VirtualFlow.embV_getCell;
            embQ_vGetCellNs0 = javafx.scene.control.skin.VirtualFlow.embV_getCellNs;
            embQ_vSetIdx0 = javafx.scene.control.skin.VirtualFlow.embV_setIdx;
            embQ_vSetIdxNs0 = javafx.scene.control.skin.VirtualFlow.embV_setIdxNs;
            embQ_vSize0 = javafx.scene.control.skin.VirtualFlow.embV_size;
            embQ_vSizeNs0 = javafx.scene.control.skin.VirtualFlow.embV_sizeNs;
            embQ_vRealize0 = javafx.scene.control.skin.VirtualFlow.embV_sizeRealize;
            embQ_vRecalc0 = javafx.scene.control.skin.VirtualFlow.embV_recalc;
            embQ_vRecalcNs0 = javafx.scene.control.skin.VirtualFlow.embV_recalcNs;""")

    # rewrite the slow report: per-pulse deltas + label
    rep("""        System.err.println("   LAYOUT_BY_CLASS " + Parent.embLayTop(7));
        System.err.println("   LAYOUT_SUMMARY  " + Parent.embLaySummary());""",
"""        System.err.println("   WHERE " + embWhere());
        System.err.println("   LAYOUT_BY_CLASS(thisPulse) " + Parent.embLayTop(7));
        System.err.println("   LAYOUT_SUMMARY(thisPulse)  " + Parent.embLaySummary());
        final long dGetCell = javafx.scene.control.skin.VirtualFlow.embV_getCell - embQ_vGetCell0;
        final long dSetIdx = javafx.scene.control.skin.VirtualFlow.embV_setIdx - embQ_vSetIdx0;
        final long dSetIdxNs = javafx.scene.control.skin.VirtualFlow.embV_setIdxNs - embQ_vSetIdxNs0;
        final long dSize = javafx.scene.control.skin.VirtualFlow.embV_size - embQ_vSize0;
        final long dRealize = javafx.scene.control.skin.VirtualFlow.embV_sizeRealize - embQ_vRealize0;
        final long dRecalc = javafx.scene.control.skin.VirtualFlow.embV_recalc - embQ_vRecalc0;
        final long dRecalcNs = javafx.scene.control.skin.VirtualFlow.embV_recalcNs - embQ_vRecalcNs0;
        System.err.println("   VFLOW(thisPulse) getCell=" + dGetCell
                + " setCellIndex=" + dSetIdx + "/" + (dSetIdxNs / 1000000L) + "ms"
                + (dSetIdx > 0 ? (" (" + (dSetIdxNs / 1000000L / Math.max(1, dSetIdx)) + "ms each)") : "")
                + " getOrCreateCellSize=" + dSize + " (realized=" + dRealize + ")"
                + " recalcEst=" + dRecalc + "/" + (dRecalcNs / 1000000L) + "ms"
                + " || state: cellCount=" + javafx.scene.control.skin.VirtualFlow.embVCellCount
                + " cells=" + javafx.scene.control.skin.VirtualFlow.embVCells
                + " pile=" + javafx.scene.control.skin.VirtualFlow.embVPile
                + " fixed=" + javafx.scene.control.skin.VirtualFlow.embVFixed
                + "/" + javafx.scene.control.skin.VirtualFlow.embVFixedSize);""")

open(target, "w", encoding='utf-8').write(s)
print("   continuous-profiler upgrade applied to " + which)
