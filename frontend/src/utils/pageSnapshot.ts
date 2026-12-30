// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Leo Song

/** Pages that make slides, with the prefix their `usePersistedState` keys use. */
const PREFIX = { lyrics: 'lyrics.', youtube: 'youtube.', ocr: 'ocr.' } as const;
export type PptSourcePage = keyof typeof PREFIX;

/** Everything the page has filled in, so the Songs Library can reopen it.
 *  Not the result of the last run: that belongs to an earlier file. */
export function takePageSnapshot(page: PptSourcePage): Record<string, unknown> {
  const snapshot: Record<string, unknown> = {};
  for (const key of Object.keys(window.sessionStorage)) {
    if (!key.startsWith(PREFIX[page])) continue;
    const name = key.slice(PREFIX[page].length);
    if (name === 'preview' || name === 'filename') continue;
    try {
      snapshot[name] = JSON.parse(window.sessionStorage.getItem(key) ?? 'null');
    } catch {
      /* not written by usePersistedState */
    }
  }
  return snapshot;
}

/** Put a snapshot back where the page reads it when it opens. */
export function restorePageSnapshot(page: PptSourcePage, snapshot: Record<string, unknown>): void {
  for (const key of Object.keys(window.sessionStorage)) {
    if (key.startsWith(PREFIX[page])) window.sessionStorage.removeItem(key);
  }
  for (const [name, value] of Object.entries(snapshot)) {
    window.sessionStorage.setItem(PREFIX[page] + name, JSON.stringify(value));
  }
}
