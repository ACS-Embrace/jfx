/*
 * Copyright (c) 2007, 2025, Oracle and/or its affiliates. All rights reserved.
 * DO NOT ALTER OR REMOVE COPYRIGHT NOTICES OR THIS FILE HEADER.
 *
 * This code is free software; you can redistribute it and/or modify it
 * under the terms of the GNU General Public License version 2 only, as
 * published by the Free Software Foundation.  Oracle designates this
 * particular file as subject to the "Classpath" exception as provided
 * by Oracle in the LICENSE file that accompanied this code.
 *
 * This code is distributed in the hope that it will be useful, but WITHOUT
 * ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or
 * FITNESS FOR A PARTICULAR PURPOSE.  See the GNU General Public License
 * version 2 for more details (a copy is included in the LICENSE file that
 * accompanied this code).
 *
 * You should have received a copy of the GNU General Public License version
 * 2 along with this work; if not, write to the Free Software Foundation,
 * Inc., 51 Franklin St, Fifth Floor, Boston, MA 02110-1301 USA.
 *
 * Please contact Oracle, 500 Oracle Parkway, Redwood Shores, CA 94065 USA
 * or visit www.oracle.com if you need additional information or have any
 * questions.
 */

package com.sun.marlin;

import static com.sun.marlin.MarlinConst.LOG_OFF_HEAP_MALLOC;
import java.lang.reflect.Field;
import sun.misc.Unsafe;

/**
 * Static (mobile) build: the JavaFX 26 OffHeapArray API backed by sun.misc.Unsafe, as in JavaFX 24.
 * The Foreign Memory API version needs native-image foreign support, which the Android build disables.
 */
@SuppressWarnings("removal")
final class OffHeapArray {

    private static final Unsafe UNSAFE;

    static {
        try {
            final Field field = Unsafe.class.getDeclaredField("theUnsafe");
            field.setAccessible(true);
            UNSAFE = (Unsafe) field.get(null);
        } catch (Exception e) {
            throw new InternalError("Unable to get sun.misc.Unsafe instance", e);
        }
    }

    // size of int / float
    static final int SIZE_INT = 4;

    private final boolean global;
    private long address;
    private long length;
    private int used;

    OffHeapArray(final Object parent, final long len, boolean global) {
        this.global = global;
        // note: may throw OOME:
        this.address = UNSAFE.allocateMemory(len);
        this.length = len;

        if (LOG_OFF_HEAP_MALLOC) {
            MarlinUtils.logInfo(System.currentTimeMillis()
                                + ": OffHeapArray.allocateMemory =   "
                                + len + " to addr = " + this.address
                                + " global = " + global);
        }

        if (!global) {
            // Register a cleaning function to ensure freeing off-heap memory:
            MarlinUtils.getCleaner().register(parent, this::free);
        }
    }

    long getLength() {
        return length;
    }

    int getUsed() {
        return used;
    }

    void setUsed(int used) {
        this.used = used;
    }

    void incrementUsed(int increment) {
        this.used += increment;
    }

    void resize(final long len) {
        if (global) {
            throw new UnsupportedOperationException("Cannot resize a global OffHeapArray");
        }
        // note: may throw OOME:
        this.address = UNSAFE.reallocateMemory(address, len);
        this.length = len;

        if (LOG_OFF_HEAP_MALLOC) {
            MarlinUtils.logInfo(System.currentTimeMillis()
                                + ": OffHeapArray.reallocateMemory = "
                                + len + " to addr = " + this.address);
        }
    }

    void free() {
        UNSAFE.freeMemory(this.address);
        if (LOG_OFF_HEAP_MALLOC) {
            MarlinUtils.logInfo(System.currentTimeMillis()
                                + ": OffHeapArray.freeMemory =       "
                                + this.length
                                + " at addr = " + this.address);
        }
        this.address = 0L;
    }

    void fill(final byte val) {
        UNSAFE.setMemory(this.address, this.length, val);
    }

    void putByte(long offset, byte val) {
        UNSAFE.putByte(address + offset, val);
    }

    void putInt(long offset, int val) {
        UNSAFE.putInt(address + offset, val);
    }

    byte getByte(long offset) {
        return UNSAFE.getByte(address + offset);
    }

    int getInt(long offset) {
        return UNSAFE.getInt(address + offset);
    }
}
