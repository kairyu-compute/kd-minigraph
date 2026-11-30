# Third-Party Notices for kd-minigraph (GreyhoundPG)

This package (`kd-minigraph` 0.1.0rc1, internal codename `GreyhoundPG`) is a derivative of `lh3/minigraph` under the MIT License. Upstream copyrights and licenses are preserved verbatim in `LICENSE.txt`.

## Upstream and Bundled Components

1. **minigraph** (`v0.21`, commit `7e3e65c5e55a10e2968f32cef5c04eee9330521b`)
   - Source: https://github.com/lh3/minigraph
   - Copyright: Copyright (c) 2019- Dana-Farber Cancer Institute (authored by Heng Li)
   - License: MIT License (see `LICENSE.txt`)

2. **klib headers** (`kalloc.h`, `kavl.h`, `kdq.h`, `ketopt.h`, `khashl.h`, `krmq.h`, `kseq.h`, `ksort.h`, `kstring.h`, `kthread.h`, `kvec.h`, `kvec-km.h`)
   - Source: Bundled in upstream `lh3/minigraph` `v0.21`
   - Copyright: Attractive Chaos and Heng Li
   - License: MIT License

3. **PostgreSQL Win32 gettimeofday compatibility snippet** (in `sys.c`)
   - Copyright: Copyright (c) 2003 SRA, Inc.; Copyright (c) 2003 SKC, Inc.
   - License: PostgreSQL License (permissive; preserved verbatim in `sys.c`)

## Dynamically Linked Libraries

4. **libdeflate** (optional acceleration, disabled when compiled with `HAVE_LIBDEFLATE=0`)
   - Source: https://github.com/ebiggers/libdeflate
   - License: MIT License

5. **zlib** (system library / streaming fallback)
   - Source: https://zlib.net/
   - License: zlib License
