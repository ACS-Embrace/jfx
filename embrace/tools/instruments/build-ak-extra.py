import sys
# Fixes the two arm-AI instrument defects. STRICTLY ADDITIVE - every line arm AI printed is
# still printed unchanged, so yesterday's captures stay comparable.
#
# Defect 1: the matching timer wrapped reapplyCss(), which RECURSES into children, so its time
#           was inclusive and could not be summed or averaged. Fixed by timing the actual
#           matching call (CssStyleHelper.createStyleHelper) which does NOT recurse.
#           That is also precisely what JDK-8322964 optimises, so it is the number that decides
#           whether the backport helps.
# Defect 2: pctOfCss divided by embQ_cssT, the doCSSPass bracket - but doProcessCSS also runs
#           from INSIDE the layout pass, so the numerator included work the denominator did not
#           cover and percentages could exceed 100. Fixed by snapshotting at the end of
#           doCSSPass, so CSS work is split into in-bracket and out-of-bracket, and by
#           reporting against the whole pulse as well.
target = sys.argv[1]; which = sys.argv[2]
s = open(target, encoding='utf-8').read()

def rep(old, new, n=1):
    global s
    c = s.count(old)
    assert c == n, "expected %d of %r, found %d" % (n, old[:70], c)
    s = s.replace(old, new, n)

if which == 'node':
    # extend the counter block added by build-csssplit.py
    rep("""    public static long embC_nodes, embC_clean, embC_reapply, embC_reapplyNs,
                       embC_apply, embC_applyNs;""",
"""    public static long embC_nodes, embC_clean, embC_reapply, embC_reapplyNs,
                       embC_apply, embC_applyNs;
    // EXCLUSIVE selector-matching cost: createStyleHelper does not recurse into children,
    // unlike reapplyCss, so these can be summed and averaged.
    public static long embC_match, embC_matchNs;""")

    # the exclusive matching timer, around the one real matching call
    rep("""        styleHelper = CssStyleHelper.createStyleHelper(this);

        // REAPPLY to my children, too.""",
"""        embC_match++;
        final long embM0 = System.nanoTime();
        styleHelper = CssStyleHelper.createStyleHelper(this);
        embC_matchNs += System.nanoTime() - embM0;

        // REAPPLY to my children, too.""")

elif which == 'scene':
    rep("""    static long embQ_cNodes0, embQ_cClean0, embQ_cReapply0, embQ_cReapplyNs0,
                embQ_cApply0, embQ_cApplyNs0;""",
"""    static long embQ_cNodes0, embQ_cClean0, embQ_cReapply0, embQ_cReapplyNs0,
                embQ_cApply0, embQ_cApplyNs0;
    static long embQ_cMatch0, embQ_cMatchNs0;
    // taken at the END of doCSSPass, so CSS work inside the bracket can be told apart from
    // CSS work driven by the layout pass
    static long embQ_cMatchNsAtCss, embQ_cApplyNsAtCss, embQ_cMatchAtCss, embQ_cApplyAtCss;""")

    rep("""            embQ_cApply0 = Node.embC_apply; embQ_cApplyNs0 = Node.embC_applyNs;""",
"""            embQ_cApply0 = Node.embC_apply; embQ_cApplyNs0 = Node.embC_applyNs;
            embQ_cMatch0 = Node.embC_match; embQ_cMatchNs0 = Node.embC_matchNs;""")

    rep("""            embQ_cssT = embB - embA;""",
"""            embQ_cssT = embB - embA;
            embQ_cMatchNsAtCss = Node.embC_matchNs; embQ_cApplyNsAtCss = Node.embC_applyNs;
            embQ_cMatchAtCss = Node.embC_match;     embQ_cApplyAtCss = Node.embC_apply;""")

    # additive report line, after arm AI's (kept verbatim for comparability)
    rep("""                + " (reapplyCss time is INCLUSIVE of child recursion)");""",
"""                + " (reapplyCss time is INCLUSIVE of child recursion)");
        final long dMa = Node.embC_match - embQ_cMatch0;
        final long dMaNs = Node.embC_matchNs - embQ_cMatchNs0;
        final long maInCss = embQ_cMatchNsAtCss - embQ_cMatchNs0;
        final long apInCss = embQ_cApplyNsAtCss - embQ_cApplyNs0;
        System.err.println("   CSSSPLIT2(thisPulse) MATCH createStyleHelper=" + dMa
                + "/" + (dMaNs / 1000000L) + "ms EXCLUSIVE"
                + (dMa > 0 ? (" (" + (dMaNs / Math.max(1L, dMa) / 1000L) + "us each)") : "")
                + " [inCssPass=" + (maInCss / 1000000L) + "ms"
                + " outsideCssPass=" + ((dMaNs - maInCss) / 1000000L) + "ms]"
                + " || APPLY=" + (dApNs / 1000000L) + "ms"
                + " [inCssPass=" + (apInCss / 1000000L) + "ms"
                + " outsideCssPass=" + ((dApNs - apInCss) / 1000000L) + "ms]"
                + " || pctOfPULSE: match=" + (t > 0 ? (dMaNs * 100L / t) : 0) + "%"
                + " apply=" + (t > 0 ? (dApNs * 100L / t) : 0) + "%"
                + " || cssBracket=" + (embQ_cssT / 1000000L) + "ms of pulse=" + (t / 1000000L) + "ms");""")

open(target, "w", encoding='utf-8').write(s)
print("   AK extra instrument applied to " + which)
