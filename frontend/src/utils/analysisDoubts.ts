// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Leo Song
import type { AnalysisDoubts, AnalyzedSlide } from '../api/client';

export interface DoubtsText {
  title: string;
  missing: (stanza: number, firstLine: string) => string;
  weak: (slides: string) => string;
  allWeak: string;
  moveHelp: string;
  orderHelp: string;
  blockHelp: string;
}

/** What to check after an analysis and what helps, [] when all is well. */
export function doubtLines(
  doubts: AnalysisDoubts | null, slides: Pick<AnalyzedSlide, 'stanza_idx'>[], text: DoubtsText,
): string[] {
  if (!doubts) return []; // analyzed by an earlier version, in this browser tab
  const { missing_lyrics: missing, weak_slides: weak } = doubts;
  if (missing.length + weak.length === 0) return [];
  // Lyrics in one block are shown as they are written already.
  const inOneBlock = missing.length === 0 && slides.every((slide) => slide.stanza_idx <= 0);
  return [
    ...missing.map((lyrics) => text.missing(lyrics.stanza_idx + 1, lyrics.first_line)),
    ...(weak.length === 0 ? [] : [
      weak.length === slides.length ? text.allWeak : text.weak(weak.map((i) => i + 1).join(', ')),
      text.moveHelp,
    ]),
    inOneBlock ? text.blockHelp : text.orderHelp,
  ];
}
