# Licensing

**Not legal advice.** This records the factual position, gathered from the files themselves and from the
project's own documentation, so that a proper review starts from evidence rather than assumption.

## What the files say

Every file we patch carries this header:

> Copyright (c) Oracle and/or its affiliates. All rights reserved.
> DO NOT ALTER OR REMOVE COPYRIGHT NOTICES OR THIS FILE HEADER.
>
> This code is free software; you can redistribute it and/or modify it under the terms of the **GNU
> General Public License version 2 only**, as published by the Free Software Foundation. Oracle
> designates this particular file as subject to the **"Classpath" exception**.

So: **GPLv2-only, with the Classpath exception**, per file, by Oracle's designation.

## What that means here

- **Linking does not force anything.** The Classpath exception exists precisely to permit linking
  independent modules and distributing the result under terms of your choosing. **An application does
  not become GPL by shipping JavaFX.**
- **Modifying and distributing does require GPL compliance for the modifications.** The exception covers
  *linking*, not *alteration*. The patches in this repo are modifications of GPLv2 code, so **they are
  GPLv2**, and a public fork is the natural way to satisfy that.
- **Keep the library and the application distinct.** Ours are structurally separate: we replace `.class`
  entries inside JavaFX's own jars and change no application code.
- **Never touch the licence headers.** Removing the Classpath exception from a file and distributing the
  result would likely pull other code in the distribution under GPLv2. A fork preserves the headers by
  default, which is one more reason this is a fork rather than a folder of patch files.
- **Do not paste incompatibly-licensed code into a GPLv2 file.** Relevant only in that our own fix must
  be original work, which it is.

## When the obligation starts

**With our first patched release, not retrospectively.**

This was initially recorded the wrong way round, and the correction matters enough to keep visible:

> ⚠️ **An earlier draft of this document claimed "we already distribute modified GPLv2 JavaFX inside the
> app", and argued the obligation therefore already existed. That was wrong on two counts.** Any
> modification in what shipped before these patches is **Gluon's**, not ours — we consume their prebuilt
> static SDK. And the Java in that SDK is **not modified at all**: it is pristine upstream `21+12`,
> verified by blob hash, with a single one-line difference across the entire SDK, unrelated to CSS.
> Gluon's contribution is the static native build, not Java changes.
>
> **So these patches are the first Java modification of JavaFX in this chain, and the first that is
> ours.** The conclusion (publish publicly) is unchanged, but a review starting from the wrong reason
> could have scoped itself wrongly.

**Still owed:** a proper review confirming how source availability is discharged for shipped
applications. A public repo plus a reference in the app's legal notices would be the usual answer, but
that is for the review to decide.

## Contributing upstream

**Deferred** — noted as a future consideration rather than planned work. The requirements, so they are
known in advance rather than discovered late:

1. **Sign the Oracle Contributor Agreement.** Once only. It does not ask for copyright to be given up;
   it grants the project the right to distribute the code without restriction, and asserts the code is
   yours to contribute.
2. **Discuss on `openjfx-dev` BEFORE opening a pull request.** The project asks for this explicitly, so
   duplicate work and known constraints surface first. **A cold PR would be the wrong move.**
3. Follow `CONTRIBUTING.md` and the Code Review Policies.

This is why the patches sit as **separate commits** on one branch: either can be treated independently
if this is ever picked up, at no cost now.

The `RefList` fix is the strong candidate. It is small, it is against code still present in current
JavaFX, and there are per-device measurements with a stated noise floor behind it.

## Sources

- [OpenJDK: GPLv2 + Classpath Exception](https://openjdk.org/legal/gplv2+ce.html)
- [GPL-2.0-with-classpath-exception (SPDX)](https://spdx.org/licenses/GPL-2.0-with-classpath-exception.html)
- [jfx/CONTRIBUTING.md](https://github.com/openjdk/jfx/blob/master/CONTRIBUTING.md)
- [OpenJDK Developers' Guide: Contributing](https://openjdk.org/contribute/)
