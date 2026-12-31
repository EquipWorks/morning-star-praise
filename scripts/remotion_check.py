# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Leo Song
"""Finds code of the Remotion packages in built web pages. The release ZIP is
for people who only make slides and may not have a Remotion license.

It needs nothing but Python, so that try_release.py can use it on any computer.
"""
from __future__ import annotations

import re
from collections.abc import Iterable

# Strings that only occur when code of the Remotion packages is bundled.
REMOTION_SIGNATURES = (
    b"@remotion/",
    b"remotion.dev",
    b"registerRoot",
    b"calculateMetadata",
    b"AbsoluteFill",
    b"delayRender",
    b"continueRender",
    b"compositionManager",
    b"mediabunny",
)
# A small import can leave none of them, but Vite still lists its package:
# "## remotion - 4.0.552 (SEE LICENSE IN LICENSE.md)"
LISTED_PACKAGE = re.compile(r"^## (@remotion/\S+|remotion|mediabunny) ", re.MULTILINE)


def refuse_remotion_code(pages: Iterable[tuple[str, bytes]], licenses: str) -> None:
    """Stop if a built file, given as its name and content, carries Remotion code,
    or if the list of the packages in the pages names one of Remotion's."""
    scripts = 0
    for name, data in pages:
        scripts += name.endswith(".js")
        for signature in REMOTION_SIGNATURES:
            if signature in data:
                raise SystemExit(
                    f"{name} contains Remotion code ({signature.decode()}). The release ZIP must "
                    "carry none of it: scripts/build_release.py builds the pages without the video part.")
    if not scripts:
        raise SystemExit("There is no JavaScript in the built pages, so they cannot be checked for Remotion code.")
    if listed := LISTED_PACKAGE.search(licenses):
        raise SystemExit(f"The license list of the built pages names a package with Remotion code: {listed[1]}")
