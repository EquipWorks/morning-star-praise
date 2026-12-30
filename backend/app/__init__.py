# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Leo Song
"""Backend app package.

The warnings filter below runs before any submodule is imported, which means
it is in effect by the time FastAPI routers pull in ``google-genai`` /
``yt-dlp`` / etc. and those packages transitively import ``requests``. It
silences the cosmetic ``RequestsDependencyWarning`` raised when a sibling
package (paddlex, in some envs) pins ``chardet`` above requests's
compatibility upper bound — the HTTP path still works fine.
"""

import sys
import warnings

# uv never gets here with an older Python. An environment made before 3.13 became
# the minimum does, when a script or a pip user starts it directly. This file must
# therefore keep to syntax that old versions can read.
if sys.version_info < (3, 13):
    sys.exit(
        "Morning Star Praise needs Python 3.13 or newer, but this is Python {}.{}.\n"
        "Install uv (https://docs.astral.sh/uv/) and run this in the project folder. "
        "It brings the right Python:\n\n    uv run --project backend msp serve\n\n"
        "If you used videos or other optional parts, add them again: "
        "see \"Updating\" in README.md.".format(*sys.version_info[:2])
    )

warnings.filterwarnings(
    "ignore",
    message=r"urllib3 .* or chardet .*/charset_normalizer .* doesn't match a supported version!",
)
