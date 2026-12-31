// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Leo Song
/** Opening a song from the Songs Library shows that song and nothing else. */
import assert from 'node:assert/strict';
import { test } from 'node:test';
import {
  hasUnsavedWork, restorePageSnapshot, takePageSnapshot, videoPageFields, wouldLoseWork,
} from '../src/utils/pageSnapshot.ts';
import {
  currentWordDraftSignature, fieldsFromWordDraft, sendToSlides, sendToVideo,
  VIDEO_WORDS_FILES,
} from '../src/utils/wordLyricsHandoff.ts';

const WORD = {
  title: '我知谁掌管明天', titleEn: 'I Know Who Holds Tomorrow',
  collectionZh: '教会圣诗', collectionEn: 'Hymns',
  primaryLyrics: '我不知明天将如何', secondaryLyrics: "I don't know about tomorrow",
  combinedLyrics: "我不知明天将如何\nI don't know about tomorrow",
};
const PREFIX = { lyrics: 'lyrics.', 'worship-video': 'worshipVideo.' };

function tab(entries: Record<string, unknown> = {}): Storage {
  const map = new Map(Object.entries(entries).map(([k, v]) => [k, JSON.stringify(v)]));
  return {
    get length() { return map.size; },
    key: (i: number) => [...map.keys()][i] ?? null,
    getItem: (k: string) => map.get(k) ?? null,
    setItem: (k: string, v: string) => { map.set(k, v); },
    removeItem: (k: string) => { map.delete(k); },
    clear: () => map.clear(),
  };
}

const video = (snapshot: Record<string, unknown>, files = {}) =>
  videoPageFields({ snapshot, analysisId: null, filename: null, srtFilename: null, ...files });

for (const page of ['lyrics', 'worship-video'] as const) {
  test(`${page}: empty fields stay empty after a Word import and another song`, () => {
    const p = PREFIX[page];
    const storage = tab({
      'app.wordLyricsSharedDraft': WORD,
      [`${p}title`]: 'Another song', [`${p}titleEn`]: 'Another', [`${p}composer`]: 'Someone',
      [`${p}analysisId`]: 'old', [`${p}job`]: { status: 'done' }, [`${p}wordDraftSignature`]: '',
    });
    const saved = { title: 'Amazing Grace', titleEn: '', collectionZh: null, lyrics: 'Amazing grace' };
    restorePageSnapshot(page, page === 'lyrics' ? saved : video(saved), storage);

    const { wordDraftSignature, ...shown } = takePageSnapshot(page, storage);
    // The page fills empty fields only from a Word draft it has not seen.
    assert.equal(wordDraftSignature, currentWordDraftSignature(storage));
    assert.notEqual(wordDraftSignature, '');
    assert.deepEqual(shown, { title: 'Amazing Grace', titleEn: '', lyrics: 'Amazing grace' });
  });

  test(`${page}: asks only when something would be lost`, () => {
    const p = PREFIX[page];
    const storage = tab({ [`${p}language`]: 'en', [`${p}maxLines`]: 4, [`${p}title`]: ' ' });
    assert.equal(hasUnsavedWork(page, storage), false);
    storage.setItem(`${p}lyrics`, '"typed by hand"');
    assert.equal(hasUnsavedWork(page, storage), true);
    restorePageSnapshot(page, { title: 'Saved', lyrics: 'Saved words' }, storage);
    assert.equal(hasUnsavedWork(page, storage), false); // still in the library
    storage.setItem(`${p}maxLines`, '6');
    storage.setItem(`${p}wordDraftSignature`, '"seen"');
    assert.equal(hasUnsavedWork(page, storage), false); // not the person's work
    storage.setItem(`${p}lyrics`, '"Saved words, corrected"');
    assert.equal(hasUnsavedWork(page, storage), true);
  });
}

test('YouTube and score pages ask too', () => {
  assert.equal(hasUnsavedWork('youtube', tab({ 'youtube.frames': [{ text: 'a' }] })), true);
  assert.equal(hasUnsavedWork('ocr', tab({ 'ocr.rawLyrics': 'a' })), true);
  assert.equal(hasUnsavedWork('ocr', tab({ 'youtube.lyrics': 'a', 'ocr.slides': [] })), false);
});

test('a saved video brings its own files and spacing, and no edits of the page before', () => {
  const storage = tab({
    'worshipVideo.timingEdits': { 0: { sungStart: 1 } }, 'worshipVideo.bgOverrides': { 0: 3 },
    'worshipVideo.timingEdits.a1': { 0: { sungStart: 1 } }, // by an earlier version
  });
  restorePageSnapshot('worship-video', video(
    { title: 'A', lineSpacing: 1.2, primaryFontSize: null },
    { analysisId: 'a1', filename: 'a.mp4', srtFilename: 'a.srt' },
  ), storage);
  const shown = takePageSnapshot('worship-video', storage);
  assert.equal(shown.analysisId, 'a1');
  assert.equal((shown.job as { video_filename: string }).video_filename, 'a.mp4');
  assert.deepEqual([shown.lineSpacing, shown.englishLineSpacing, shown.primaryFontSize], [1.2, 1.2, null]);
  assert.deepEqual(Object.keys(shown).filter((name) => /timingEdits|bgOverrides/.test(name)), []);
  assert.equal(video({ chineseLineSpacing: null, englishLineSpacing: 1.5 }).lineSpacing, null);
});

test('a saved video brings the backgrounds of single slides, whoever saved it', () => {
  const chosen = { 1: 42 };
  for (const snapshot of [
    { bgOverrides: chosen },
    { 'bgOverrides.a1': chosen },
    { 'bgOverrides.before': chosen }, // the entry has another analysis since
    { 'bgOverrides.before': { 1: 7 }, 'bgOverrides.a1': chosen },
  ]) {
    const storage = tab();
    restorePageSnapshot('worship-video', video({ title: 'A', ...snapshot }, { analysisId: 'a1' }), storage);
    const shown = takePageSnapshot('worship-video', storage);
    assert.deepEqual(shown.bgOverrides, chosen);
    assert.equal(Object.keys(shown).some((name) => name.startsWith('bgOverrides.')), false);
    assert.equal(hasUnsavedWork('worship-video', storage), false);
  }
});

test('a Word draft fills an empty page or its own song, never another one', () => {
  const draft = { ...WORD, lyrics: WORD.primaryLyrics };
  const empty = { title: '', titleEn: '', collectionZh: '', collectionEn: '', lyrics: '' };
  assert.equal(fieldsFromWordDraft(empty, draft).lyrics, WORD.primaryLyrics);
  assert.deepEqual(
    fieldsFromWordDraft({ ...empty, title: WORD.title, lyrics: 'edited' }, draft),
    { titleEn: WORD.titleEn, collectionZh: WORD.collectionZh, collectionEn: WORD.collectionEn });
  for (const title of ['Amazing Grace', '']) {
    assert.deepEqual(fieldsFromWordDraft({ ...empty, title, lyrics: 'Amazing grace' }, draft), {});
  }
  assert.deepEqual(fieldsFromWordDraft({ ...empty, title: 'Amazing Grace' }, draft), {});
});

test('asks when only the chosen YouTube frames were changed', () => {
  const storage = tab();
  restorePageSnapshot('youtube', { frames: [{ text: 'a' }, { text: 'b' }], selectedFrameIndices: [0, 1] }, storage);
  assert.equal(hasUnsavedWork('youtube', storage), false);
  storage.setItem('youtube.selectedFrameIndices', '[0]');
  assert.equal(hasUnsavedWork('youtube', storage), true);
});

test('another Word song does not keep the author or score of the song before', async () => {
  const song = (p: string) => ({
    [`${p}title`]: 'Another song', [`${p}composer`]: 'Someone', [`${p}sheetSession`]: 's1',
    [`${p}sheetFilename`]: 'score.png', [`${p}sheetCrops`]: [{ filename: 'a.png' }], [`${p}maxLines`]: 4,
  });
  const storage = tab({ ...song('lyrics.'), ...song('worshipVideo.') });
  const forgotten: string[] = [];
  sendToSlides(WORD, storage);
  await sendToVideo(WORD, storage, async (names) => { forgotten.push(...names); });
  for (const page of ['lyrics', 'worship-video'] as const) {
    assert.deepEqual(takePageSnapshot(page, storage), { title: 'Another song', maxLines: 4 });
  }
  assert.deepEqual(forgotten, [...VIDEO_WORDS_FILES, 'worshipVideo.audioFile']);
});

test('a recording that was chosen first stays for the Word song', async () => {
  for (const before of [{}, { 'worshipVideo.title': WORD.title, 'worshipVideo.lyrics': 'edited' }]) {
    const forgotten: string[] = [];
    await sendToVideo(WORD, tab(before), async (names) => { forgotten.push(...names); });
    assert.deepEqual(forgotten, VIDEO_WORDS_FILES);
  }
});

test('sending a Word song asks before a score is lost, and loses nothing when it fails', async () => {
  const noFile = async () => false;
  assert.equal(await wouldLoseWork('lyrics', tab(), noFile), false);
  assert.equal(await wouldLoseWork('lyrics', tab({ 'lyrics.sheetSession': 's1' }), noFile), true);
  assert.equal(await wouldLoseWork('worship-video', tab({ 'worshipVideo.sheetSession': 's1' }), noFile), true);
  assert.equal(await wouldLoseWork('worship-video', tab(), async () => true), true);

  const full = tab({ 'lyrics.composer': 'Someone', 'worshipVideo.sheetSession': 's1' });
  full.setItem = () => { throw new DOMException('full', 'QuotaExceededError'); };
  assert.throws(() => sendToSlides(WORD, full));
  await assert.rejects(sendToVideo(WORD, full, () => assert.fail('the score file is still needed')),
    { name: 'QuotaExceededError' });
  assert.equal(full.length, 2);
});

test('a song that does not fit leaves the page as it was', () => {
  const storage = tab({
    'lyrics.title': 'Typed', 'lyrics.lyrics': 'by hand', 'lyrics.preview': [1],
    'library.opened.lyrics': 'x', 'youtube.title': 'Other page',
  });
  const all = () => Object.fromEntries(
    Array.from({ length: storage.length }, (_, i) => storage.key(i)!)
      .sort().map((key) => [key, storage.getItem(key)]));
  const before = all();
  const write = storage.setItem;
  storage.setItem = (key, value) => {
    if (value.length > 100) throw new DOMException('full', 'QuotaExceededError');
    write(key, value);
  };
  assert.throws(() => restorePageSnapshot(
    'lyrics', { title: 'Saved', composer: 'New', lyrics: 'long '.repeat(50) }, storage));
  assert.deepEqual(all(), before);
});
