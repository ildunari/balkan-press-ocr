#!/usr/bin/env python3
"""Compatibility wrapper redirecting to `scripts/alto_rewrite.py`.

In v1.0.1, `align_alto.py` was an early PDF-bbox prototype that reconstructed new
ALTO 4.4 XML from scratch. Independent audit demonstrated that reconstructing XML
breaks library viewers (altering IDs, units, blocks, and namespaces) and could
duplicate words across split boxes.

As of v1.1.0, use `scripts/alto_rewrite.py` directly for byte-level,
structure-preserving in-place ALTO XML rewriting. This wrapper delegates to
`alto_rewrite.main()` so existing CLI invocations keep working safely.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from alto_rewrite import align_geometry_to_vision, main, patch_alto_bytes, rewrite_alto_file, verify_structure_unchanged  # noqa: F401

if __name__ == "__main__":
    raise SystemExit(main())
