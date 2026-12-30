// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Leo Song

import { forgetStoredFiles } from '../hooks/usePersistedFile.ts';

export interface WordLyricsToSlidesPayload {
  title: string;
  titleEn?: string;
  collectionZh?: string;
  collectionEn?: string;
  primaryLyrics: string;
  secondaryLyrics: string;
}

export interface WordLyricsToVideoPayload {
  title: string;
  titleEn?: string;
  collectionZh?: string;
  collectionEn?: string;
  combinedLyrics: string;
}

export interface SharedWordLyricsDraft {
  title: string;
  titleEn: string;
  collectionZh: string;
  collectionEn: string;
  primaryLyrics: string;
  secondaryLyrics: string;
  combinedLyrics: string;
}

const TO_SLIDES_KEY = 'app.wordLyricsToSlides';
const TO_VIDEO_KEY = 'app.wordLyricsToVideo';
const SHARED_DRAFT_KEY = 'app.wordLyricsSharedDraft';

/** The score file of the video page, kept with `usePersistedFile`. */
export const VIDEO_SCORE_FILE = 'worshipVideo.sheetFile';

/** The author and score belong to the song before, and Word files have neither. */
function dropAuthorAndScore(prefix: string, storage: Storage): void {
  for (const name of ['composer', 'sheetSession', 'sheetFilename', 'sheetCrops']) {
    storage.removeItem(prefix + name);
  }
}

function readStoredString(key: string, storage: Storage): string {
  try {
    const raw = storage.getItem(key);
    if (raw === null) return '';
    const value = JSON.parse(raw);
    return typeof value === 'string' ? value : '';
  } catch {
    return '';
  }
}

function consume<T>(key: string): T | null {
  const raw = window.sessionStorage.getItem(key);
  if (!raw) return null;
  window.sessionStorage.removeItem(key);
  try {
    return JSON.parse(raw) as T;
  } catch {
    return null;
  }
}

export function slidesDraftExists(storage: Storage = window.sessionStorage): boolean {
  return Boolean(
    readStoredString('lyrics.title', storage).trim()
      || readStoredString('lyrics.lyrics', storage).trim()
      || readStoredString('lyrics.translatedLyrics', storage).trim()
      || readStoredString('lyrics.sheetSession', storage),
  );
}

export function videoDraftExists(storage: Storage = window.sessionStorage): boolean {
  return Boolean(
    readStoredString('worshipVideo.title', storage).trim()
      || readStoredString('worshipVideo.lyrics', storage).trim()
      || readStoredString('worshipVideo.sheetSession', storage),
  );
}

export function sendToSlides(
  payload: WordLyricsToSlidesPayload, storage: Storage = window.sessionStorage,
): void {
  storage.setItem(TO_SLIDES_KEY, JSON.stringify(payload));
  dropAuthorAndScore('lyrics.', storage);
}

export async function sendToVideo(
  payload: WordLyricsToVideoPayload,
  storage: Storage = window.sessionStorage,
  forgetFiles = forgetStoredFiles,
): Promise<void> {
  storage.setItem(TO_VIDEO_KEY, JSON.stringify(payload));
  dropAuthorAndScore('worshipVideo.', storage);
  await forgetFiles([VIDEO_SCORE_FILE]);
}

export function consumeSlidesHandoff(): WordLyricsToSlidesPayload | null {
  return consume<WordLyricsToSlidesPayload>(TO_SLIDES_KEY);
}

export function consumeVideoHandoff(): WordLyricsToVideoPayload | null {
  return consume<WordLyricsToVideoPayload>(TO_VIDEO_KEY);
}

export function saveWordLyricsDraft(payload: SharedWordLyricsDraft): void {
  window.sessionStorage.setItem(SHARED_DRAFT_KEY, JSON.stringify(payload));
}

export function readWordLyricsDraft(
  storage: Storage = window.sessionStorage,
): SharedWordLyricsDraft | null {
  const raw = storage.getItem(SHARED_DRAFT_KEY);
  if (!raw) return null;
  try {
    return JSON.parse(raw) as SharedWordLyricsDraft;
  } catch {
    return null;
  }
}

export function wordLyricsDraftSignature(payload: SharedWordLyricsDraft): string {
  const serialized = JSON.stringify(payload);
  let hash = 2166136261;
  for (let index = 0; index < serialized.length; index += 1) {
    hash ^= serialized.charCodeAt(index);
    hash = Math.imul(hash, 16777619);
  }
  return (hash >>> 0).toString(36);
}

/** '' without a draft. */
export function currentWordDraftSignature(storage: Storage = window.sessionStorage): string {
  const draft = readWordLyricsDraft(storage);
  return draft ? wordLyricsDraftSignature(draft) : '';
}

export interface SongFields {
  title: string;
  titleEn: string;
  collectionZh: string;
  collectionEn: string;
  lyrics: string;
  translatedLyrics?: string;
}

/** The empty fields of a page that the Word draft can fill: none when the page
 *  already has the title or lyrics of another song. */
export function fieldsFromWordDraft(page: SongFields, draft: SongFields): Partial<SongFields> {
  const same = (name: 'title' | 'lyrics') => page[name].trim() === draft[name].trim();
  const sameSong = page.title.trim() ? same('title') : same('lyrics');
  if ((page.title.trim() || page.lyrics.trim()) && !sameSong) return {};
  const names = (Object.keys(page) as (keyof SongFields)[]).filter((name) => !page[name]?.trim());
  return Object.fromEntries(names.map((name) => [name, draft[name] ?? '']));
}

export function clearWordLyricsDraft(): void {
  window.sessionStorage.removeItem(SHARED_DRAFT_KEY);
}
