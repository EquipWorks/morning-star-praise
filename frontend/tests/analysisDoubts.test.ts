// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Leo Song
import assert from 'node:assert/strict';
import { test } from 'node:test';
import type { AnalysisDoubts } from '../src/api/client.ts';
import { UI_TEXT } from '../src/hooks/useLanguage.ts';
import { doubtLines } from '../src/utils/analysisDoubts.ts';

const { en, zh } = { en: UI_TEXT.en.worshipVideo.doubts, zh: UI_TEXT.zh.worshipVideo.doubts };
const slides = (...stanzas: number[]) => stanzas.map((stanza_idx) => ({ stanza_idx }));
const missing = [{ stanza_idx: 1, first_line: 'One family,' }];
const lines = (doubts: AnalysisDoubts | null, stanzas: number[], text = en) =>
  doubtLines(doubts, slides(...stanzas), text);

test('nothing to check, or an analysis of an earlier version, shows nothing', () => {
  assert.deepEqual(lines({ missing_lyrics: [], weak_slides: [] }, [0, 1, 1]), []);
  assert.deepEqual(lines(null, [0, 1]), []);
});

test('missing lyrics are quoted and weak slides numbered as on the page', () => {
  for (const text of [en, zh]) {
    const found = lines({ missing_lyrics: missing, weak_slides: [0, 3] }, [0, 2, 3, 4], text).join('\n');
    assert.match(found, /2.*One family,/);
    assert.match(found, /1, 4/);
    assert.ok(found.includes(text.moveHelp) && found.includes(text.orderHelp));
  }
});

test('a verse that is only not sung needs no correction of times', () => {
  const found = lines({ missing_lyrics: missing, weak_slides: [] }, [0, 2]);
  assert.ok(!found.includes(en.moveHelp));
});

test('says so when no slide fits', () => {
  assert.ok(lines({ missing_lyrics: [], weak_slides: [0, 1] }, [0, 1]).includes(en.allWeak));
});

test('lyrics that already are one block are not told to become one', () => {
  for (const block of [[0, 0, 0], [-1, -1]]) {
    const found = lines({ missing_lyrics: [], weak_slides: [0, 1] }, block);
    assert.ok(found.includes(en.blockHelp) && !found.includes(en.orderHelp));
  }
});
