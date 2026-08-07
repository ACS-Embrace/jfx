import sys
target = sys.argv[1]; which = sys.argv[2]
s = open(target, encoding='utf-8').read()

def rep(old, new, n=1):
    global s
    c = s.count(old)
    assert c == n, "expected %d of %r, found %d" % (n, old[:70], c)
    s = s.replace(old, new, n)

if which == 'node':
    # Split the CSS pass per node: selector matching (reapplyCss -> createStyleHelper)
    # vs style APPLICATION (transitionToState). Counters are public so Scene can report
    # per-pulse deltas alongside the labelled operation.
    # CAVEAT: reapplyCss on a Parent may recurse into children, so its time is inclusive.
    rep("""    private void doProcessCSS() {

        // Nothing to do...
        if (cssFlag == CssFlags.CLEAN) return;

        // if REAPPLY was deferred, process it now...
        if (cssFlag == CssFlags.REAPPLY) {
            reapplyCss();
        }

        // Clear the flag first in case the flag is set to something
        // other than clean by downstream processing.
        cssFlag = CssFlags.CLEAN;

        // Transition to the new state and apply styles
        if (styleHelper != null && getScene() != null) {
            styleHelper.transitionToState(this);
        }
    }""",
"""    // ===== EMBRACE CSS-PASS SPLIT ================================================
    // Closes the last unmeasured link: what share of the CSS pass is selector matching
    // (reapplyCss -> createStyleHelper) versus style APPLICATION (transitionToState)?
    // Every CSS conclusion so far chained through createStyleHelper without ever measuring
    // its share of doCSSPass. reapplyCss time is INCLUSIVE (it can recurse into children).
    public static long embC_nodes, embC_clean, embC_reapply, embC_reapplyNs,
                       embC_apply, embC_applyNs;

    private void doProcessCSS() {

        embC_nodes++;
        // Nothing to do...
        if (cssFlag == CssFlags.CLEAN) { embC_clean++; return; }

        // if REAPPLY was deferred, process it now...
        if (cssFlag == CssFlags.REAPPLY) {
            embC_reapply++;
            final long embR0 = System.nanoTime();
            reapplyCss();
            embC_reapplyNs += System.nanoTime() - embR0;
        }

        // Clear the flag first in case the flag is set to something
        // other than clean by downstream processing.
        cssFlag = CssFlags.CLEAN;

        // Transition to the new state and apply styles
        if (styleHelper != null && getScene() != null) {
            embC_apply++;
            final long embA0 = System.nanoTime();
            styleHelper.transitionToState(this);
            embC_applyNs += System.nanoTime() - embA0;
        }
    }""")

elif which == 'scene':
    # snapshot Node's counters at pulse start
    rep("            embQScene = Scene.this;",
"""            embQScene = Scene.this;
            embQ_cNodes0 = Node.embC_nodes; embQ_cClean0 = Node.embC_clean;
            embQ_cReapply0 = Node.embC_reapply; embQ_cReapplyNs0 = Node.embC_reapplyNs;
            embQ_cApply0 = Node.embC_apply; embQ_cApplyNs0 = Node.embC_applyNs;""")
    rep("    static long embQ_vGetCell0, embQ_vGetCellNs0, embQ_vSetIdx0, embQ_vSetIdxNs0,",
"""    static long embQ_cNodes0, embQ_cClean0, embQ_cReapply0, embQ_cReapplyNs0,
                embQ_cApply0, embQ_cApplyNs0;
    static long embQ_vGetCell0, embQ_vGetCellNs0, embQ_vSetIdx0, embQ_vSetIdxNs0,""")
    # report the CSS split per pulse, right after the WHERE line
    rep('        System.err.println("   WHERE " + embWhere());',
"""        System.err.println("   WHERE " + embWhere());
        final long dN = Node.embC_nodes - embQ_cNodes0;
        final long dCl = Node.embC_clean - embQ_cClean0;
        final long dRe = Node.embC_reapply - embQ_cReapply0;
        final long dReNs = Node.embC_reapplyNs - embQ_cReapplyNs0;
        final long dAp = Node.embC_apply - embQ_cApply0;
        final long dApNs = Node.embC_applyNs - embQ_cApplyNs0;
        System.err.println("   CSSPASS(thisPulse) nodesVisited=" + dN
                + " cleanSkipped=" + dCl
                + " || MATCHING reapplyCss=" + dRe + "/" + (dReNs / 1000000L) + "ms"
                + " || APPLYING transitionToState=" + dAp + "/" + (dApNs / 1000000L) + "ms"
                + " || pctOfCss: matching=" + (embQ_cssT > 0 ? (dReNs * 100L / embQ_cssT) : 0) + "%"
                + " applying=" + (embQ_cssT > 0 ? (dApNs * 100L / embQ_cssT) : 0) + "%"
                + " (reapplyCss time is INCLUSIVE of child recursion)");""")

open(target, "w", encoding='utf-8').write(s)
print("   css-pass split applied to " + which)
