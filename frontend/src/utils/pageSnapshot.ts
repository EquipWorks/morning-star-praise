// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Leo Song

import { hasStoredFile } from '../hooks/usePersistedFile.ts';
import { currentWordDraftSignature } from './wordLyricsHandoff.ts';

/** Pages whose work the Songs Library can reopen, with the prefix their
 *  `usePersistedState` keys use. */
export const PREFIX = {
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
  'extractedBgs', 'sheetSession', 'analysisId',
];
/** For these, null is a choice ("automatic", "none"). For all others it means missing. */
const MAY_BE_NULL = new Set([
  'primaryFontSize', 'secondaryFontSize', 'lineSpacing', 'englishLineSpacing',
  'sheetSession', 'structuredVerses', 'job',
]);
/** Changes in the video editor are stored for one analysis, so they never mix. */
const isEdit = (name: string) => /^(timingEdits|bgOverrides)\./.test(name);
const openedKey = (page: SourcePage) => `library.opened.${page}`;
const entryKey = (page: SourcePage) => `library.entry.${page}`;
const RENDERING_KEY = 'library.rendering';
const libraryKeys = (page: SourcePage) => [openedKey(page), entryKey(page)];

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
function workIn(snapshot: Snapshot): string {
  const filled = WORK.filter((name) => {
    const value = snapshot[name];
    if (typeof value === 'string') return value.trim() !== '';
    return Array.isArray(value) ? value.length > 0 : Boolean(value);
  });
  // Backgrounds alone are quickly chosen again.
  return filled.some((name) => name !== 'selectedBgIds')
    ? JSON.stringify(filled.map((name) => [name, snapshot[name]])) : '';
}

const workOf = (page: SourcePage, storage: Storage) => workIn(takePageSnapshot(page, storage));

/** The page holds work that opening another song would lose. A song that was
 *  opened from the library or saved there, and not changed since, is not lost. */
export function hasUnsavedWork(
  page: SourcePage, storage: Storage = window.sessionStorage,
): boolean {
  const work = workOf(page, storage);
  return work !== '' && work !== storage.getItem(openedKey(page));
}

/** Whether to ask before another song replaces what is on the page. A file
 *  counts when it is all there is: the saved song brings its own. */
export async function wouldLoseWork(
  page: SourcePage, storage: Storage = window.sessionStorage, hasFile = hasStoredFile,
): Promise<boolean> {
  return workOf(page, storage) ? hasUnsavedWork(page, storage) : hasFile(PAGE_FILES[page]);
}

/** A person chose another file, which the library does not have. */
export function markUnsaved(page: SourcePage, storage: Storage = window.sessionStorage): void {
  storage.removeItem(openedKey(page));
  const started = page === 'worship-video' && storage.getItem(RENDERING_KEY);
  if (started) {
    try {
      storage.setItem(RENDERING_KEY, JSON.stringify({ ...JSON.parse(started), work: '' }));
    } catch {
      storage.removeItem(RENDERING_KEY);
    }
  }
}

/** The entry of the Songs Library that the song on a page was saved as. */
export interface LibraryEntry extends SongText {
  id: number;
  /** The person wants the next result as an entry of its own. */
  asNew?: boolean;
  /** The version (created_at) of the entry, so a save from another window
   *  cannot silently overwrite it. */
  createdAt?: string | null;
}
export interface SongText { title: string; lyrics: string }

const ENTRY_EVENT = 'library.entry.changed';
const REPLACED_EVENT = 'library.entry.replaced';
/** Pages whose last save became a second entry instead of updating the one
 *  the page held, because another window had changed it meanwhile. */
const replacedPages = new Set<SourcePage>();

export function notifyEntryReplaced(page: SourcePage): void {
  replacedPages.add(page);
  if (typeof window !== 'undefined') window.dispatchEvent(new Event(REPLACED_EVENT));
}

export function entryReplaced(page: SourcePage): boolean {
  return replacedPages.has(page);
}

export function clearEntryReplaced(page: SourcePage): void {
  if (replacedPages.delete(page) && typeof window !== 'undefined') {
    window.dispatchEvent(new Event(REPLACED_EVENT));
  }
}

export function onEntryReplaced(listener: () => void): () => void {
  window.addEventListener(REPLACED_EVENT, listener);
  return () => window.removeEventListener(REPLACED_EVENT, listener);
}

export function readLibraryEntry(
  page: SourcePage, storage: Storage = window.sessionStorage,
): LibraryEntry | null {
  try {
    return JSON.parse(storage.getItem(entryKey(page)) ?? 'null') as LibraryEntry | null;
  } catch {
    // A corrupt value means no entry, not a blank page.
    return null;
  }
}

export function writeLibraryEntry(
  page: SourcePage, entry: LibraryEntry | null, storage: Storage = window.sessionStorage,
): void {
  if (entry) storage.setItem(entryKey(page), JSON.stringify(entry));
  else storage.removeItem(entryKey(page));
  if (typeof window !== 'undefined') window.dispatchEvent(new Event(ENTRY_EVENT));
}

export function onLibraryEntryChange(listener: () => void): () => void {
  window.addEventListener(ENTRY_EVENT, listener);
  return () => window.removeEventListener(ENTRY_EVENT, listener);
}

/** Someone can type the next song over the last one, but only when the lyrics
 *  are clearly the same song: the same title with at least two thirds of the
 *  distinct lines in common, counted against the longer of the two songs, or
 *  another title and exactly the same lines. Repeated lines count once;
 *  when in doubt it is a new song — an extra entry is better than a lost one. */
export function isSameSong(saved: SongText, now: SongText): boolean {
  const lines = (lyrics: string) =>
    [...new Set(lyrics.split('\n').map((line) => line.trim()).filter(Boolean))];
  const before = lines(saved.lyrics);
  const after = lines(now.lyrics);
  if (saved.title.trim() && saved.title.trim() === now.title.trim()) {
    const longer = Math.max(before.length, after.length);
    const shared = after.filter((line) => before.includes(line)).length;
    return longer > 0 && shared * 3 >= longer * 2;
  }
  return after.length > 0 && before.length === after.length && after.every((line) => before.includes(line));
}

/** The entry that the next result updates, if any. */
export function entryToUpdate(
  page: SourcePage, song: SongText, storage: Storage = window.sessionStorage,
): number | undefined {
  const entry = readLibraryEntry(page, storage);
  return entry && !entry.asNew && isSameSong(entry, song) ? entry.id : undefined;
}

/** The script conversion keeps one entry: the guard compares the page's own
 *  text with the saved one, so the two scripts never face each other. */
export function rememberConverted(
  page: SourcePage, song: SongText, converted: string, storage: Storage = window.sessionStorage,
): void {
  const entry = readLibraryEntry(page, storage);
  if (entry && isSameSong(entry, song)) writeLibraryEntry(page, { ...entry, lyrics: converted }, storage);
}

/** The library now has this snapshot of the page. */
export function rememberSaved(
  page: SourcePage, id: number, snapshot: Snapshot, song: SongText,
  storage: Storage = window.sessionStorage, createdAt?: string | null,
): void {
  keepSaved(page, id, workIn(snapshot), song, storage, createdAt);
}

function keepSaved(
  page: SourcePage, id: number, work: string, song: SongText, storage: Storage,
  createdAt?: string | null,
): void {
  const previous = readLibraryEntry(page, storage);
  // The page meant to update ``previous``; a different id means the backend
  // kept this save as a second entry because the first one changed meanwhile.
  if (previous && previous.id !== id && !previous.asNew && isSameSong(previous, song)) {
    notifyEntryReplaced(page);
  }
  try {
    storage.setItem(openedKey(page), work);
    writeLibraryEntry(page, { id, title: song.title, lyrics: song.lyrics, createdAt: createdAt ?? null }, storage);
    // An update in place means the last save is no longer a second version.
    if (previous && previous.id === id) clearEntryReplaced(page);
  } catch {
    // Too little storage. Do not update an entry that may belong to another song.
    storage.removeItem(openedKey(page));
    writeLibraryEntry(page, null, storage);
  }
}

/** A video is saved minutes after it was started, and the page can change meanwhile. */
export function rememberRendering(song: SongText, storage: Storage = window.sessionStorage): void {
  try {
    storage.setItem(RENDERING_KEY, JSON.stringify(
      { work: workOf('worship-video', storage), title: song.title, lyrics: song.lyrics }));
  } catch {
    storage.removeItem(RENDERING_KEY);
  }
}

export function rememberRendered(
  id: number, storage: Storage = window.sessionStorage, createdAt?: string | null,
): void {
  const started = storage.getItem(RENDERING_KEY);
  if (started === null) return;
  storage.removeItem(RENDERING_KEY);
  const { work, ...song } = JSON.parse(started) as SongText & { work: string };
  keepSaved('worship-video', id, work, song, storage, createdAt);
}

/** Songs keep the backdrop they were saved with, until another one is chosen in Settings. */
export function forgetPagePadding(storage: Storage = window.sessionStorage): void {
  for (const prefix of Object.values(PREFIX)) storage.removeItem(`${prefix}paddingStyle`);
}

/** Put a saved song where the page reads it when it opens. Whatever the song
 *  leaves empty stays empty: nothing of the last song or Word file remains.
 *  If the browser's storage is too full, puts everything back and throws. */
export function restorePageSnapshot(
  page: SourcePage, snapshot: Snapshot, storage: Storage = window.sessionStorage,
  id?: number, createdAt?: string | null,
): void {
  const before = [...pageKeys(page, storage), ...libraryKeys(page)]
    .map((key) => [key, storage.getItem(key)] as const);
  try {
    writePageSnapshot(page, snapshot, storage);
    writeLibraryEntry(page, id === undefined ? null : {
      id, title: String(snapshot.title ?? ''), lyrics: songLyrics(snapshot),
      createdAt: createdAt ?? null,
    }, storage);
    // Opening a song starts fresh: the last save is no longer a second version.
    clearEntryReplaced(page);
  } catch (error) {
    for (const key of [...pageKeys(page, storage), ...libraryKeys(page)]) storage.removeItem(key);
    for (const [key, value] of before) if (value !== null) storage.setItem(key, value);
    throw error;
  }
}

/** The lines that tell one song from another. For slides made of video pictures, their addresses. */
export function songLyrics(snapshot: Snapshot): string {
  const frames = snapshot.mode === 'frames' && Array.isArray(snapshot.frames) ? snapshot.frames : null;
  return frames
    ? frames.map((frame) => (frame as { image_url?: string }).image_url ?? '').join('\n')
    : String(snapshot.lyrics ?? '');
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
  if (page === 'worship-video') storage.removeItem(RENDERING_KEY);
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
