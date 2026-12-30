# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Leo Song
"""The one way to turn a file name from a request into a file on this computer."""
from __future__ import annotations

import re
from pathlib import Path

# Checked as text, before a path is built: looking at a path can already have
# effects, and a name never needs a separator, a drive or a leading dot.
_PLAIN_NAME = re.compile(r"[^./\\:\x00-\x1f][^/\\:\x00-\x1f]*")


def file_inside(root: Path, *names: str) -> Path | None:
    """The existing file ``root/<names>``, or None. Each name is one plain name."""
    if not names or not all(_PLAIN_NAME.fullmatch(name) for name in names):
        return None
    base = root.resolve()
    path = base.joinpath(*names).resolve()
    return path if path.is_relative_to(base) and path.is_file() else None
