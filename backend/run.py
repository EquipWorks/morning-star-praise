# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Leo Song
import app  # noqa: F401  # first, so that a too old Python gets a clear message

import uvicorn

from app.config import BASE_DIR, settings

if __name__ == "__main__":
    uvicorn.run("app.main:app", host=settings.BACKEND_HOST, port=settings.BACKEND_PORT,
                # Watching the whole folder would keep scanning .venv.
                reload=True, reload_dirs=[str(BASE_DIR / "app")])
