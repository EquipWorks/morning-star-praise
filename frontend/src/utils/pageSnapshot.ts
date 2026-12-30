// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Leo Song

import { currentWordDraftSignature } from './wordLyricsHandoff.ts';

/** Pages whose work the Songs Library can reopen, with the prefix their
 *  `usePersistedState` keys use. */
const PREFIX = {
  lyrics: 'lyrics.', youtube: 'youtube.', ocr: 'ocr.', 'worship-video': 'worshipVideo.',
} as const;
export type SourcePage = keyof typeof PREFIX;
export type PptSourcePage = Exclude<SourcePage, 'worship-video'>;
type Snapshot = Record<string, unknown>;

/** Names of the files a page keeps with `usePersistedFile`. */
export const PAGE_FILES: Record<SourcePage, string[]> = {
  lyrics: [],
  youtube: [],
  ocr: ['ocr.sourceFile'],
  'worship-video': ['worshipVideo.audioFile', 'worshipVideo.lyricsFile', 'worshipVideo.sheetFile'],
};

/** What a person would miss. Everything else on a page is a setting. */
const WORK = [
  'url', 'youtubeUrl', 'title', 'titleEn', 'collectionZh', 'collectionEn', 'composer',
  'lyrics', 'translatedLyrics', 'rawLyrics', 'slides', 'frames',
  'selectedFrameIndices', 'selectedBgIds',
  'extractedBgs', 'sheetSession', 'analysisId', 'job',
];
/** For these, null is a choice ("automatic", "none"). For all others it means missing. */
const MAY_BE_NULL = new Set([
  'primaryFontSize', 'secondaryFontSize', 'lineSpacing', 'englishLineSpacing',
  'sheetSession', 'structuredVerses', 'job',
]);
/** Changes in the video editor are stored for one analysis, so they never mix. */
const isEdit = (name: string) => /^(timingEdits|bgOverrides)\./.test(name);
const openedKey = (page: SourcePage) => `library.opened.${page}`;

function pageKeys(page: SourcePage, storage: Storage): string[] {
  return Array.from({ length: storage.length }, (_, i) => storage.key(i) ?? '')
    .filter((key) => key.startsWith(PREFIX[page]))
    .sort();
}

/** Everything the page has filled in, so the Songs Library can reopen it.
 *  Not the result of the last run: that belongs to an earlier file. */
export function takePageSnapshot(
  page: SourcePage, storage: Storage = window.sessionStorage,
): Snapshot {
  const snapshot: Snapshot = {};
  for (const key of pageKeys(page, storage)) {
    const name = key.slice(PREFIX[page].length);
    if (name === 'preview' || name === 'filename') continue;
    try {
      snapshot[name] = JSON.parse(storage.getItem(key) ?? 'null');
    } catch {
      /* not written by usePersistedState */
    }
  }
  return snapshot;
}

/** The filled work fields as text, '' when there are none. */
function workOf(page: SourcePage, storage: Storage): string {
  const snapshot = takePageSnapshot(page, storage);
  const filled = WORK.filter((name) => {
    const value = snapshot[name];
    if (typeof value === 'string') return value.trim() !== '';
    return Array.isArray(value) ? value.length > 0 : Boolean(value);
  });
  return filled.length ? JSON.stringify(filled.map((name) => [name, snapshot[name]])) : '';
}

/** The page holds work that opening another song would lose. A song opened from
 *  the library and not changed since is still in the library. */
export function hasUnsavedWork(
  page: SourcePage, storage: Storage = window.sessionStorage,
): boolean {
  const work = workOf(page, storage);
  return work !== '' && work !== storage.getItem(openedKey(page));
}

/** Put a saved song where the page reads it when it opens. Whatever the song
 *  leaves empty stays empty: nothing of the last song or Word file remains.
 *  If the browser's storage is too full, puts everything back and throws. */
export function restorePageSnapshot(
  page: SourcePage, snapshot: Snapshot, storage: Storage = window.sessionStorage,
): void {
  const before = [...pageKeys(page, storage), openedKey(page)]
    .map((key) => [key, storage.getItem(key)] as const);
  try {
    writePageSnapshot(page, snapshot, storage);
  } catch (error) {
    for (const key of [...pageKeys(page, storage), openedKey(page)]) storage.removeItem(key);
    for (const [key, value] of before) if (value !== null) storage.setItem(key, value);
    throw error;
  }
}

function writePageSnapshot(page: SourcePage, snapshot: Snapshot, storage: Storage): void {
  for (const key of pageKeys(page, storage)) {
    if (!isEdit(key.slice(PREFIX[page].length))) storage.removeItem(key);
  }
  for (const [name, value] of Object.entries(snapshot)) {
    if (value === undefined || (value === null && !MAY_BE_NULL.has(name))) continue;
    storage.setItem(PREFIX[page] + name, JSON.stringify(value));
  }
  // Counts as seen, or the page would fill the empty fields from it.
  storage.setItem(
    `${PREFIX[page]}wordDraftSignature`, JSON.stringify(currentWordDraftSignature(storage)));
  storage.setItem(openedKey(page), workOf(page, storage));
}

export interface SavedVideo {
  snapshot: Snapshot;
  /** null when its files are gone. */
  analysisId: string | null;
  filename: string | null;
  srtFilename: string | null;
}

/** A saved video as the fields of the video page. */
export function videoPageFields({ snapshot, analysisId, filename, srtFilename }: SavedVideo): Snapshot {
  // The page calls the Chinese spacing "lineSpacing"; older entries have one for both.
  const { chineseLineSpacing, englishLineSpacing, lineSpacing, ...fields } = snapshot;
  const orBoth = (value: unknown) => (value === undefined ? lineSpacing : value);
  return {
    ...fields,
    lineSpacing: orBoth(chineseLineSpacing),
    englishLineSpacing: orBoth(englishLineSpacing),
    ...(analysisId && { analysisId }), // "Edit video" works without a new analysis
    ...(filename && {
      job: {
        job_id: 'restored', status: 'done', stage: 'Complete', progress: 100,
        video_filename: filename, srt_filename: srtFilename,
      },
    }),
  };
}
