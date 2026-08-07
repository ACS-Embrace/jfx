import sys
p = sys.argv[1]
s = open(p, encoding='utf-8').read()

def rep(old, new, n=1):
    global s
    c = s.count(old)
    assert c == n, "expected %d of %r, found %d" % (n, old[:70], c)
    s = s.replace(old, new, n)

# ------------------------------------------------- counters
rep("public class Scene implements EventTarget {",
"""public class Scene implements EventTarget {

    // ===== EMBRACE FULL PULSE SPLIT ==============================================
    // Arm AC showed the pulse splits ~3 ways: CSS 34-41%, layout 27-34%, "other" 25-39%.
    // "other" had never been examined. This brackets every remaining phase.
    // NOTE: `wait` covers peer.waitForRenderingToComplete()/waitForSynchronization(),
    // which BLOCK on the render thread - time there is not necessarily our CPU, it can be
    // the render pipeline being slow or genuine idling. Interpret it separately.
    static long embQ_total, embQ_pre, embQ_css, embQ_layout, embQ_post,
                embQ_bounds, embQ_wait, embQ_sync, embQ_release;
    static long embQ_pulses, embQ_slow, embQ_reports, embQ_startNs, embQ_nanoNs;
    static long embQ_preT, embQ_cssT, embQ_layoutT, embQ_postT, embQ_boundsT,
                embQ_waitT, embQ_syncT, embQ_releaseT;
    static final long EMBQ_SLOW_NS = 200L * 1000000L;
    static final long EMBQ_EVERY = 1000;

    static {
        long w = 0;
        for (int i = 0; i < 10000; i++) w += System.nanoTime();
        long c0 = System.nanoTime();
        for (int i = 0; i < 100000; i++) w += System.nanoTime();
        embQ_nanoNs = ((System.nanoTime() - c0) * 1000L) / 100000L;
        System.err.println("EMBRACE_PULSE2: init. nanoTime ~" + (embQ_nanoNs / 1000.0)
                + " ns/call (warm=" + (w != 0) + ")");
        System.err.flush();
    }

    private static String embMs(long ns) { return (ns / 1000000L) + "ms"; }
    private static String embPct(long part, long whole) {
        return whole > 0 ? (part * 100L / whole) + "%" : "0%";
    }

    static void embQSlow(long t) {
        embQ_slow++;
        final long known = embQ_preT + embQ_cssT + embQ_layoutT + embQ_postT
                         + embQ_boundsT + embQ_waitT + embQ_syncT + embQ_releaseT;
        System.err.println("EMBRACE_PULSE2_SLOW #" + embQ_slow
                + " pulse=" + embMs(t)
                + " || pre=" + embMs(embQ_preT)
                + " css=" + embMs(embQ_cssT)
                + " layout=" + embMs(embQ_layoutT)
                + " post=" + embMs(embQ_postT)
                + " bounds=" + embMs(embQ_boundsT)
                + " WAIT=" + embMs(embQ_waitT)
                + " sync=" + embMs(embQ_syncT)
                + " release=" + embMs(embQ_releaseT)
                + " unaccounted=" + embMs(t - known)
                + " || biggest: css=" + embPct(embQ_cssT, t)
                + " layout=" + embPct(embQ_layoutT, t)
                + " WAIT=" + embPct(embQ_waitT, t)
                + " sync=" + embPct(embQ_syncT, t));
        System.err.flush();
    }

    static void embQReport() {
        embQ_reports++;
        final long t = embQ_total;
        if (t == 0) return;
        final long known = embQ_pre + embQ_css + embQ_layout + embQ_post
                         + embQ_bounds + embQ_wait + embQ_sync + embQ_release;
        System.err.println("EMBRACE_PULSE2_CUM #" + embQ_reports
                + " pulses=" + embQ_pulses + " total=" + embMs(t)
                + " || pre=" + embPct(embQ_pre, t)
                + " css=" + embPct(embQ_css, t)
                + " layout=" + embPct(embQ_layout, t)
                + " post=" + embPct(embQ_post, t)
                + " bounds=" + embPct(embQ_bounds, t)
                + " WAIT=" + embPct(embQ_wait, t)
                + " sync=" + embPct(embQ_sync, t)
                + " release=" + embPct(embQ_release, t)
                + " unaccounted=" + embPct(t - known, t)
                + " || abs: css=" + embMs(embQ_css)
                + " layout=" + embMs(embQ_layout)
                + " WAIT=" + embMs(embQ_wait)
                + " sync=" + embMs(embQ_sync)
                + " || slow=" + embQ_slow);
        System.err.flush();
    }
    // ===== END EMBRACE FULL PULSE SPLIT ==========================================
""")

# ------------------------------------------------- wrapper
rep("""        @Override
        public void pulse() {
            if (Scene.this.tracker != null) {""",
"""        @Override
        public void pulse() {
            embQ_startNs = System.nanoTime();
            embQ_preT = 0; embQ_cssT = 0; embQ_layoutT = 0; embQ_postT = 0;
            embQ_boundsT = 0; embQ_waitT = 0; embQ_syncT = 0; embQ_releaseT = 0;
            try {
                embPulseImpl();
            } finally {
                final long dt = System.nanoTime() - embQ_startNs;
                embQ_total += dt;
                embQ_pre += embQ_preT; embQ_css += embQ_cssT; embQ_layout += embQ_layoutT;
                embQ_post += embQ_postT; embQ_bounds += embQ_boundsT; embQ_wait += embQ_waitT;
                embQ_sync += embQ_syncT; embQ_release += embQ_releaseT;
                embQ_pulses++;
                if (dt > EMBQ_SLOW_NS) embQSlow(dt);
                if (embQ_pulses % EMBQ_EVERY == 0) embQReport();
            }
        }

        private void embPulseImpl() {
            if (Scene.this.tracker != null) {""")

# ------------------------------------------------- pre + css + layout
rep("""            if (PULSE_LOGGING_ENABLED) {
                PulseLogger.newPhase("CSS Pass");
            }
            Scene.this.doCSSPass();

            if (PULSE_LOGGING_ENABLED) {
                PulseLogger.newPhase("Layout Pass");
            }
            Scene.this.doLayoutPass();

            // run any scene post pulse listeners immediately _after_ css / layout,
            // and before scene synchronization
            if (postLayoutPulseListeners != null) {
                for (Runnable r : postLayoutPulseListeners) {
                    r.run();
                }
            }""",
"""            final long embA = System.nanoTime();
            embQ_preT = embA - embQ_startNs;
            if (PULSE_LOGGING_ENABLED) {
                PulseLogger.newPhase("CSS Pass");
            }
            Scene.this.doCSSPass();
            final long embB = System.nanoTime();
            embQ_cssT = embB - embA;

            if (PULSE_LOGGING_ENABLED) {
                PulseLogger.newPhase("Layout Pass");
            }
            Scene.this.doLayoutPass();
            final long embC = System.nanoTime();
            embQ_layoutT = embC - embB;

            // run any scene post pulse listeners immediately _after_ css / layout,
            // and before scene synchronization
            if (postLayoutPulseListeners != null) {
                for (Runnable r : postLayoutPulseListeners) {
                    r.run();
                }
            }
            embQ_postT = System.nanoTime() - embC;""")

# ------------------------------------------------- bounds
rep("""                getRoot().updateBounds();
                if (peer != null) {""",
"""                final long embD = System.nanoTime();
                getRoot().updateBounds();
                embQ_boundsT = System.nanoTime() - embD;
                if (peer != null) {""")

# ------------------------------------------------- wait (blocking) + sync
rep("""                        peer.waitForRenderingToComplete();
                        peer.waitForSynchronization();
                        // synchronize scene properties
                        if (PULSE_LOGGING_ENABLED) {
                            PulseLogger.newPhase("Copy state to render graph");
                        }
                        syncLights();
                        synchronizeSceneProperties();
                        // Run the synchronizer
                        synchronizeSceneNodes();
                        Scene.this.mouseHandler.pulse();
                        // Tell the scene peer that it needs to repaint
                        peer.markDirty();
                    } finally {
                        peer.releaseSynchronization(true);
                    }""",
"""                        final long embE = System.nanoTime();
                        peer.waitForRenderingToComplete();
                        peer.waitForSynchronization();
                        final long embF = System.nanoTime();
                        embQ_waitT = embF - embE;
                        // synchronize scene properties
                        if (PULSE_LOGGING_ENABLED) {
                            PulseLogger.newPhase("Copy state to render graph");
                        }
                        syncLights();
                        synchronizeSceneProperties();
                        // Run the synchronizer
                        synchronizeSceneNodes();
                        Scene.this.mouseHandler.pulse();
                        // Tell the scene peer that it needs to repaint
                        peer.markDirty();
                        embQ_syncT = System.nanoTime() - embF;
                    } finally {
                        final long embG = System.nanoTime();
                        peer.releaseSynchronization(true);
                        embQ_releaseT = System.nanoTime() - embG;
                    }""")

open(p, "w", encoding='utf-8').write(s)
print("   full pulse split applied (6 edits)")
