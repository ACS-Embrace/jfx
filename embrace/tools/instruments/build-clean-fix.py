import sys
p = sys.argv[1]
s = open(p, encoding='utf-8').read()

def rep(old, new, n=1):
    global s
    c = s.count(old)
    assert c == n, "expected %d of %r, found %d" % (n, old[:70], c)
    s = s.replace(old, new, n)

# THE FIX ONLY - no timers, no counters, no nanoTime. This is the shippable form.
rep("""        final List<Reference<K>> list = new ArrayList<>();

        void add(K key) {

            for (int n=list.size()-1; 0<=n; --n) {
                final Reference<K> ref = list.get(n);
                final K k = ref.get();
                if (k == null) {
                    // stale reference, remove it.
                    list.remove(n);
                } else {
                    // already have it, bail
                    if (k == key) {
                        return;
                    }
                }
            }
            // not found, add it.
            list.add(new WeakReference<>(key));
        }

        void remove(K key) {
""",
"""        final List<Reference<K>> list = new ArrayList<>();

        // Membership index for add(). Previously add() scanned the whole list, dereferencing a
        // weak reference per entry, to decide whether `key` was already present. This list holds
        // one entry per distinct Parent using a stylesheet, so on a large screen the cost became
        // O(nodes x parents): measured on a P20 Lite at 178,546,175 scan iterations for one
        // screen, ~111 ns each, about 19.8 s of a single CSS pass.
        //
        // The membership test is identity-based, so an IdentityHashMap is an exact substitute.
        // The list, its ordering and its WeakReference semantics are unchanged, because code
        // elsewhere in this class iterates and removes from `list` directly; each of those sites
        // calls indexDirty(), so the index can never disagree with the list.
        private java.util.IdentityHashMap<K, Boolean> index;   // null => rebuild on next use

        /** Must be called whenever `list` is mutated other than through add()/remove(). */
        void indexDirty() {
            index = null;
        }

        private void rebuildIndex() {
            final java.util.IdentityHashMap<K, Boolean> m =
                    new java.util.IdentityHashMap<>(Math.max(16, list.size() * 2));
            // Also performs the stale-reference purge that add()'s old scan did as a side effect.
            for (int n = list.size() - 1; 0 <= n; --n) {
                final K k = list.get(n).get();
                if (k == null) {
                    list.remove(n);
                } else {
                    m.put(k, Boolean.TRUE);
                }
            }
            index = m;
        }

        void add(K key) {

            if (index == null) {
                rebuildIndex();
            }
            if (index.containsKey(key)) {
                return;
            }
            list.add(new WeakReference<>(key));
            index.put(key, Boolean.TRUE);
        }

        void remove(K key) {

            index = null;
""")

# the three external mutation sites
rep("""                    if (_parent == null || _parent.getScene() == scene || _parent.getScene() == null) {
                        ref.clear();
                        parentIter.remove();
                    }
                }

                if (container.parentUsers.list.isEmpty()) {""",
"""                    if (_parent == null || _parent.getScene() == scene || _parent.getScene() == null) {
                        ref.clear();
                        parentIter.remove();
                    }
                }
                container.parentUsers.indexDirty();

                if (container.parentUsers.list.isEmpty()) {""")

rep("""                            if (subSceneRoot == p.getParent()) {
                                ref.clear();
                                parentIter.remove();
                                forget(_parent); // _parent, not p!
                                break;
                            }
                            p = p.getParent();
                        }
                    }
                }""",
"""                            if (subSceneRoot == p.getParent()) {
                                ref.clear();
                                parentIter.remove();
                                forget(_parent); // _parent, not p!
                                break;
                            }
                            p = p.getParent();
                        }
                    }
                }
                container.parentUsers.indexDirty();""")

rep("""            final List<Reference<Parent>> parentList = stylesheetContainer.parentUsers.list;""",
"""            final List<Reference<Parent>> parentList = stylesheetContainer.parentUsers.list;
            stylesheetContainer.parentUsers.indexDirty();""")

open(p, "w", encoding='utf-8').write(s)
print("   CLEAN fix applied (no instrumentation)")
