// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Leo Song
/** Each verse of a score gets the music of the page it came from. */
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { scoreFromText, slidesFromVerses, type ScoreVerse } from '../src/utils/scoreSlides.ts';

/** `rows(3, 2)`: three rows of music on page 1, two on page 2. */
const rows = (...perPage: number[]) =>
  perPage.flatMap((n, page) => Array.from({ length: n }, (_, i) => ({ page: page + 1, name: `p${page + 1}r${i + 1}` })));
const verse = (page: number | undefined, ...lines: string[]): ScoreVerse => ({ number: 1, lines, page });
const shown = (verses: ScoreVerse[], music: ReturnType<typeof rows>) =>
  slidesFromVerses(verses, music).map(({ text, row }) => `${text}@${row?.name ?? 'none'}`);

test('verses on two pages get the music of their own page', () => {
  assert.deepEqual(shown([verse(1, 'a', 'b', 'c'), verse(2, 'd', 'e')], rows(3, 2)),
    ['a@p1r1', 'b@p1r2', 'c@p1r3', 'd@p2r1', 'e@p2r2']);
});

test('verses that share the rows of a page all start at the first row', () => {
  assert.deepEqual(shown([verse(1, 'a', 'b'), verse(1, 'c', 'd'), verse(2, 'e')], rows(2, 1)),
    ['a@p1r1', 'b@p1r2', 'c@p1r1', 'd@p1r2', 'e@p2r1']);
});

test('a song written out over a page goes on with the next row', () => {
  assert.deepEqual(shown([verse(1, 'a', 'b'), verse(1, 'c')], rows(3)), ['a@p1r1', 'b@p1r2', 'c@p1r3']);
});

test('no slide is blank and no line is lost', () => {
  assert.deepEqual(shown([verse(1, 'a', 'b'), verse(1, 'c')], rows(4)), ['a@p1r1', 'b@p1r2', 'c@p1r1']);
  assert.deepEqual(shown([verse(1, 'a', '', 'b', 'c', 'd')], rows(2)), ['a\nb@p1r1', 'c\nd@p1r2']);
  assert.deepEqual(shown([verse(1, 'a'), verse(2, 'b', ' ', 'c')], rows(1)), ['a@p1r1', 'b@none', 'c@none']);
});

test('work saved without page numbers uses the whole score', () => {
  assert.deepEqual(shown([verse(undefined, 'a', 'b', 'c')], rows(2, 1)), ['a@p1r1', 'b@p1r2', 'c@p2r1']);
});

test('edited text keeps the page and the pairs of its verse', () => {
  const read = { pageTexts: [], verses: [verse(1, '恩\nGrace', '典\nHow'), verse(2, '罪\nSin')] };
  const again = (text: string) => scoreFromText(text, read).verses!.map(({ lines, page }) => ({ lines, page }));
  assert.deepEqual(again('Verse 1:\n恩\nGRACE\n典\nHow\n\nVerse 2:\n罪\nSin'),
    [{ lines: ['恩\nGRACE', '典\nHow'], page: 1 }, { lines: ['罪\nSin'], page: 2 }]);
  // A verse split in two, and a new line pair after it.
  assert.deepEqual(again('恩\nGrace\n\n典\nHow\n\n罪\nSin\n新\nNew'),
    [{ lines: ['恩\nGrace'], page: 1 }, { lines: ['典\nHow'], page: 1 }, { lines: ['罪\nSin', '新\nNew'], page: 2 }]);
  assert.deepEqual(again('罪\nSin'), [{ lines: ['罪\nSin'], page: 2 }]);
});

test('text that was not sorted into verses keeps its pages too', () => {
  const read = { verses: null, pageTexts: [{ page: 1, text: 'one\ntwo\n\nchorus' }, { page: 2, text: 'three\n\nchorus' }] };
  const pages = (text: string) => scoreFromText(text, read).pageTexts.map(({ page, text }) => [page, text]);
  assert.deepEqual(pages('one\ntwo!\n\nchorus\n\nthree\n\nchorus'), [[1, 'one\ntwo!\n\nchorus'], [2, 'three\n\nchorus']]);
  assert.deepEqual(pages('one\n\nthree\n\none'), [[1, 'one'], [2, 'three'], [1, 'one']]);
  assert.deepEqual(scoreFromText('new', { verses: null, pageTexts: [] }).pageTexts, [{ text: 'new' }]);
});

test('edited text keeps its order, and each part the music it had', () => {
  const after = (text: string, music: ReturnType<typeof rows>, ...verses: ScoreVerse[]) =>
    shown(scoreFromText(text, { pageTexts: [], verses }).verses!, music);
  const [a, b] = [verse(1, 'a', 'b'), verse(2, 'c', 'd')];
  // A verse sung again at the end.
  assert.deepEqual(after('a\nb\n\nc\nd\n\na\nb', rows(2, 2), a, b),
    ['a@p1r1', 'b@p1r2', 'c@p2r1', 'd@p2r2', 'a@p1r1', 'b@p1r2']);
  // Two verses that changed places.
  assert.deepEqual(after('c\nd\n\na\nb', rows(2, 2), a, b), ['c@p2r1', 'd@p2r2', 'a@p1r1', 'b@p1r2']);
  // One verse deleted, the other one split.
  assert.deepEqual(after('a\n\nb', rows(2, 2), a, b), ['a@p1r1', 'b@p1r2']);
  // The chorus of a song that is written out over one page.
  assert.deepEqual(after('a\nb\n\nx\n\na\nb\n\nx', rows(3), a, verse(1, 'x')),
    ['a@p1r1', 'b@p1r2', 'x@p1r3', 'a@p1r1', 'b@p1r2', 'x@p1r3']);
  // Corrected, deleted and repeated lines do not move the others.
  const long = verse(1, 'a', 'b', 'c', 'd');
  assert.deepEqual(after('A\nb\nc\nd', rows(4), long), ['A@p1r1', 'b@p1r2', 'c@p1r3', 'd@p1r4']);
  assert.deepEqual(after('a\nc\nd', rows(4), long), ['a@p1r1', 'c@p1r3', 'd@p1r4']);
  assert.deepEqual(after('a\nb\n\nC\nd', rows(4), long), ['a@p1r1', 'b@p1r2', 'C@p1r3', 'd@p1r4']);
  assert.deepEqual(after('Holy\na\n\nHoly\nb', rows(4), verse(1, 'Holy', 'a', 'Holy', 'b')),
    ['Holy@p1r1', 'a@p1r2', 'Holy@p1r3', 'b@p1r4']);
  assert.deepEqual(after('x\ny\n\nZ\nw', rows(2), verse(1, 'x', 'y'), verse(1, 'z', 'w')),
    ['x@p1r1', 'y@p1r2', 'Z@p1r1', 'w@p1r2']);
  // New words only: the place in the text decides.
  assert.deepEqual(after('a\nb\n\nnew', rows(2, 1), a, verse(2, 'c')), ['a@p1r1', 'b@p1r2', 'new@p2r1']);
});
