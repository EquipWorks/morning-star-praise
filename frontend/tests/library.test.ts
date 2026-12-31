// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Leo Song
/** Which entry of the Songs Library the next result belongs to. */
import assert from 'node:assert/strict';
import { test } from 'node:test';
import {
  entryToUpdate, forgetPagePadding, hasUnsavedWork, isSameSong, markUnsaved, readLibraryEntry,
  clearEntryReplaced, entryReplaced, notifyEntryReplaced, rememberConverted, rememberRendered, rememberRendering,
  rememberSaved, renderingStarted, restorePageSnapshot, takePageSnapshot, withoutStored, wouldLoseWork,
  writeLibraryEntry,
} from '../src/utils/pageSnapshot.ts';
import { analyzedFromPlan } from '../src/utils/worshipPlan.ts';
import { mergeVideoJobStatus, type VideoJobStatus } from '../src/api/client.ts';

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
const GRACE = { title: 'Amazing Grace', lyrics: 'Amazing grace\nhow sweet the sound' };
// A normal-length song: one line fixed in it is still two thirds shared.
const NORMAL = { title: 'A normal song', lyrics: 'first line\nsecond line\nthird line\nfourth line\nfifth line\nsixth line' };

test('a reopened song updates its entry, unless the person wants a new one', () => {
  const storage = tab();
  restorePageSnapshot('lyrics', NORMAL, storage, 7);
  // One line fixed in a normal song is the same song: the entry updates.
  assert.equal(entryToUpdate('lyrics', { ...NORMAL, lyrics: NORMAL.lyrics.replace('third line', 'third line corrected') }, storage), 7);
  writeLibraryEntry('lyrics', { ...readLibraryEntry('lyrics', storage)!, asNew: true }, storage);
  assert.equal(entryToUpdate('lyrics', GRACE, storage), undefined);
  // The second version is now the one that the page shows.
  rememberSaved('lyrics', 8, GRACE, GRACE, storage);
  assert.equal(entryToUpdate('lyrics', GRACE, storage), 8);
  assert.equal(entryToUpdate('ocr', GRACE, storage), undefined);
});

test('the next song typed over the last one does not replace it in the library', () => {
  assert.equal(isSameSong(GRACE, { title: 'Holy, Holy, Holy', lyrics: 'Holy, holy, holy' }), false);
  assert.equal(isSameSong(GRACE, { title: 'Grace', lyrics: GRACE.lyrics }), true);
  assert.equal(isSameSong({ title: '', lyrics: '' }, { title: '', lyrics: 'a' }), false);
  // The same title with different lyrics is a new song, not an update.
  assert.equal(isSameSong(GRACE, { title: 'Amazing Grace', lyrics: 'a different song entirely' }), false);
  // The same title with one shared line is a new song: one line in common
  // (a chorus word such as 哈利路亚 or 阿们) must not overwrite the song above.
  assert.equal(isSameSong({ title: 'Hymn', lyrics: 'one\ntwo\nthree' }, { title: 'Hymn', lyrics: 'one\nfour\nfive' }), false);
  // The same title with a shared chorus of half the lines is a new song too.
  assert.equal(isSameSong({ title: 'Hymn', lyrics: 'c1\nc2\nv1\nv2' }, { title: 'Hymn', lyrics: 'c1\nc2\nw1\nw2' }), false);
  // A line repeated four times in each song counts once: one shared line
  // between two longer songs is still a new song.
  assert.equal(isSameSong({ title: 'Hymn', lyrics: 'same\nsame\nsame\nsame\np\nq' }, { title: 'Hymn', lyrics: 'same\nsame\nsame\nsame\nr\ns' }), false);
  // One line fixed in a normal song is the same song: the entry updates.
  assert.equal(isSameSong(NORMAL, { ...NORMAL, lyrics: NORMAL.lyrics.replace('third line', 'third line corrected') }), true);
  // Half matching lyrics under another title is a new song as well.
  assert.equal(isSameSong(GRACE, { title: 'Grace', lyrics: 'Amazing grace\nnew line' }), false);
  // A line repeated many times counts once: one real line is the same song.
  assert.equal(isSameSong({ title: 'x', lyrics: 'same\nsame\nsame\nsame' }, { title: 'y', lyrics: 'same' }), true);
  const storage = tab();
  restorePageSnapshot('lyrics', GRACE, storage, 7);
  assert.equal(entryToUpdate('lyrics', { title: 'Holy', lyrics: 'Holy, holy' }, storage), undefined);
});

test('a song stays the same one in the other Chinese script', () => {
  const saved = { title: '奇异恩典', lyrics: '奇异恩典\n何等甘甜' };
  const storage = tab();
  restorePageSnapshot('lyrics', saved, storage, 7);
  rememberConverted('lyrics', saved, '奇異恩典\n何等甘甜甜', storage);
  assert.equal(entryToUpdate('lyrics', { title: '奇異恩典', lyrics: '奇異恩典\n何等甘甜甜' }, storage), 7);
});

test('does not ask about a song that was saved, until it is changed', async () => {
  const storage = tab({ 'lyrics.title': GRACE.title, 'lyrics.lyrics': GRACE.lyrics });
  assert.equal(await wouldLoseWork('lyrics', storage), true);
  assert.equal(await wouldLoseWork('lyrics', tab({ 'lyrics.selectedBgIds': [1] })), false);
  rememberSaved('lyrics', 7, takePageSnapshot('lyrics', storage), GRACE, storage);
  assert.equal(await wouldLoseWork('lyrics', storage), false);
  storage.setItem('lyrics.composer', '"John Newton"');
  assert.equal(await wouldLoseWork('lyrics', storage), true);
});

test('what changes while a video is made is not counted as saved', () => {
  const storage = tab({ 'worshipVideo.title': GRACE.title, 'worshipVideo.lyrics': GRACE.lyrics });
  rememberRendering(GRACE, {}, storage);
  renderingStarted('j1', storage);
  storage.setItem('worshipVideo.composer', '"John Newton"');
  rememberRendered({ job_id: 'j1', library_id: 9 }, storage);
  assert.equal(entryToUpdate('worship-video', GRACE, storage), 9);
  assert.equal(hasUnsavedWork('worship-video', storage), true);
  rememberRendered({ job_id: 'j1', library_id: 10 }, storage); // the page reads the finished job again
  assert.equal(entryToUpdate('worship-video', GRACE, storage), 9);

  storage.removeItem('worshipVideo.composer');
  rememberRendering(GRACE, {}, storage);
  markUnsaved('worship-video', storage); // another recording was chosen meanwhile
  renderingStarted('j2', storage);
  rememberRendered({ job_id: 'j2', library_id: 9 }, storage);
  assert.equal(hasUnsavedWork('worship-video', storage), true);
});

test('a render stores the timing that was sent, on another analysis', () => {
  const sent = { 0: { sungStart: 6 }, 1: { sungStart: 9 } };
  const storage = tab({
    'worshipVideo.title': GRACE.title, 'worshipVideo.lyrics': GRACE.lyrics,
    'worshipVideo.analysisId': 'a1', 'worshipVideo.bgOverrides': { 1: 5 },
  });
  assert.equal(hasUnsavedWork('worship-video', storage), true);
  storage.setItem('worshipVideo.timingEdits', JSON.stringify(sent));
  rememberRendering(GRACE, sent, storage);
  // The page still shows the job before; its result is not this one's.
  assert.equal(rememberRendered({ job_id: 'j0', library_id: 3 }, storage), null);
  renderingStarted('j1', storage);
  assert.equal(rememberRendered({ job_id: 'j0', library_id: 3 }, storage), null);
  const stored = rememberRendered({ job_id: 'j1', library_id: 9, analysis_id: 'a2' }, storage);
  assert.deepEqual(stored, sent);

  // What the page does next leaves nothing unsaved, unless something changed meanwhile.
  storage.setItem('worshipVideo.analysisId', '"a2"');
  storage.setItem('worshipVideo.timingEdits', JSON.stringify(withoutStored(sent, sent)));
  assert.equal(hasUnsavedWork('worship-video', storage), false);
  const later = { ...sent, 1: { sungStart: 11 }, 2: { sungStart: 20 } };
  assert.deepEqual(withoutStored(later, sent), { 1: { sungStart: 11 }, 2: { sungStart: 20 } });
  storage.setItem('worshipVideo.timingEdits', JSON.stringify(withoutStored(later, sent)));
  assert.equal(hasUnsavedWork('worship-video', storage), true);
});

test('a render that the server refused leaves nothing behind', () => {
  const storage = tab({ 'worshipVideo.title': GRACE.title });
  rememberRendering(GRACE, {}, storage);
  renderingStarted(null, storage);
  assert.equal(storage.getItem('library.rendering'), null);
});

test('"save as a new one", chosen during a render, is meant for the next one', () => {
  const storage = tab();
  writeLibraryEntry('worship-video', { id: 7, ...GRACE }, storage);
  rememberRendering(GRACE, {}, storage);
  renderingStarted('j1', storage);
  writeLibraryEntry('worship-video', { ...readLibraryEntry('worship-video', storage)!, asNew: true }, storage);
  rememberRendered({ job_id: 'j1', library_id: 7 }, storage);
  assert.equal(entryToUpdate('worship-video', GRACE, storage), undefined);
  rememberRendering(GRACE, {}, storage);
  renderingStarted('j2', storage);
  rememberRendered({ job_id: 'j2', library_id: 8 }, storage);
  assert.equal(entryToUpdate('worship-video', GRACE, storage), 8);
});

test('opening a song ends the notice about another window', () => {
  notifyEntryReplaced('worship-video');
  restorePageSnapshot('worship-video', GRACE, tab(), 7);
  assert.equal(entryReplaced('worship-video'), false);
  clearEntryReplaced('worship-video');
});

test('the notice about another window is not shown for the next song', () => {
  const storage = tab();
  rememberSaved('worship-video', 7, GRACE, GRACE, storage);
  rememberSaved('worship-video', 8, GRACE, GRACE, storage); // kept as a second entry
  assert.equal(entryReplaced('worship-video'), true);
  rememberSaved('worship-video', 9, NORMAL, NORMAL, storage); // typed over it, or from Word
  assert.equal(entryReplaced('worship-video'), false);
  clearEntryReplaced('worship-video');
});

test('a song keeps its backdrop until another one is chosen in Settings', () => {
  const storage = tab();
  restorePageSnapshot('lyrics', { ...GRACE, paddingStyle: 'none' }, storage, 7);
  assert.equal(takePageSnapshot('lyrics', storage).paddingStyle, 'none');
  forgetPagePadding(storage);
  assert.equal('paddingStyle' in takePageSnapshot('lyrics', storage), false);
});

test('"Edit video" gets its slides back from the plan on the server', () => {
  const plan = {
    occurrences: [], chunk_stanza_idx: [0], chunk_background_group: [0],
    timed: [
      { text: 'a', start: 1, end: 3, sung_start: 1.5, sung_end: 2.5, lead: 0.5 },
      { text: 'b', start: 3, end: 5, lead: 0 },
    ],
  } as unknown as Parameters<typeof analyzedFromPlan>[0];
  assert.deepEqual(analyzedFromPlan(plan).slides, [
    { text: 'a', start_sec: 1, end_sec: 3, sung_start_sec: 1.5, sung_end_sec: 2.5, lead_sec: 0.5,
      stanza_idx: 0, background_group_idx: 0 },
    { text: 'b', start_sec: 3, end_sec: 5, sung_start_sec: 3, sung_end_sec: 5, lead_sec: 0,
      stanza_idx: -1, background_group_idx: 0 },
  ]);
});

test('a corrupt entry value or a full storage does not blank the page', () => {
  const storage = tab();
  storage.setItem('library.entry.lyrics', '{not json'); // not what writeLibraryEntry writes
  assert.equal(readLibraryEntry('lyrics', storage), null);
  assert.equal(entryToUpdate('lyrics', GRACE, storage), undefined);
  // Storage full: choosing a file must not throw out of the page.
  const full: Storage = {
    get length() { return 1; },
    key: (i: number) => (i === 0 ? 'library.rendering' : null),
    getItem: (k: string) => (k === 'library.rendering' ? '{"work":"w","title":"t","lyrics":"l"}' : null),
    setItem: () => { throw new Error('QuotaExceededError'); },
    removeItem: () => {},
    clear: () => {},
  };
  markUnsaved('worship-video', full); // would throw without the guard
});

test('a job poll that only gained the SRT, the library id or the video re-renders', () => {
  const base: VideoJobStatus = {
    status: 'processing', progress: 50, stage: 'Rendering',
    video_filename: null, srt_filename: null, error: null, library_id: null,
  };
  // Every displayed field is the same: the poll result is the old object.
  assert.equal(mergeVideoJobStatus(base, { ...base }), base);
  // Each of these arriving on its own must reach the page.
  for (const only of [
    { srt_filename: 'v.srt' },
    { library_id: 7 },
    { video_filename: 'v.mp4', status: 'done' },
  ] as Partial<VideoJobStatus>[]) {
    const later = { ...base, ...only } as VideoJobStatus;
    assert.equal(mergeVideoJobStatus(base, later), later);
  }
});
