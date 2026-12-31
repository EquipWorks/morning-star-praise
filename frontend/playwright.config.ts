// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Leo Song
import { defineConfig, devices } from '@playwright/test';

// Not a port that the app or its development server uses.
const PORT = Number(process.env.E2E_PORT ?? 8790);
const url = `http://127.0.0.1:${PORT}`;

/** Opens the built pages in a browser: `npm run test:e2e`. */
export default defineConfig({
  testDir: 'e2e',
  outputDir: 'node_modules/.tmp/e2e',
  fullyParallel: true,
  forbidOnly: Boolean(process.env.CI),
  timeout: 30_000,
  use: { ...devices['Desktop Chrome'], baseURL: url, trace: 'retain-on-failure' },
  webServer: {
    command: `uv run --project ../backend --extra llm --extra sheet --extra library python e2e/server.py ${PORT}`,
    url: `${url}/api/health`,
    timeout: 180_000, // the first run installs the Python packages
  },
});
