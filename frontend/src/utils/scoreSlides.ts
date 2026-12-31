// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Leo Song
/** Which words of a score go on which slide, and which row of music belongs to them. */

export interface ScoreVerse {
  number: number;
  /** One entry per row of music. A Chinese line and its English line can be one entry. */
  lines: string[];
  /** Page of the score, from 1. Missing in work saved by earlier versions. */
  page?: number;
  /** Where an edited verse was on its page. Missing in verses as they were read. */
  place?: Place;
}

/** Counted in lines: `before` the verse on its page, `inside` the verse before
 *  this part of it, and all on the page. */
interface Place { before: number; inside: number; onPage: number }

export interface PageText {
  text: string;
  /** Page of the score, from 1. Missing when only the whole text is known. */
  page?: number;
}

/** The words of a score: sorted into verses, or only the text of each page. */
export interface ScoreText {
  verses: ScoreVerse[] | null;
  pageTexts: PageText[];
}

export interface ScoreSlide<Row> {
  text: string;
  /** null when no music was found on the page of these words. */
  row: Row | null;
}

/** The label the page writes above each verse. */
const isLabel = (line: string) => /^Verse \d+:$/.test(line.trim());

/** Blocks between blank lines, without the "Verse 1:" labels. */
function blocksOf(text: string): string[][] {
  return text.split(/\n\s*\n/)
    .map((block) => block.split('\n').map((line) => line.trim()).filter((line) => line && !isLabel(line)))
    .filter((lines) => lines.length > 0);
}

export function withoutLabels(text: string): string {
  return blocksOf(text).map((lines) => lines.join('\n')).join('\n\n');
}

function placeOf(verses: ScoreVerse[], index: number): Place {
  const count = (some: ScoreVerse[]) =>
    some.reduce((sum, verse) => sum + (verse.page === verses[index].page ? verse.lines.length : 0), 0);
  return { before: count(verses.slice(0, index)), inside: 0, onPage: count(verses) };
}

/** One slide per row of music and verse, with music from the verse's own page.
 *  Several verses that share the rows all start at the first one. A verse with
 *  fewer lines than rows gives fewer slides, never blank ones. With more (two
 *  languages that were not paired), neighbours share a slide, so no line is lost. */
export function slidesFromVerses<Row extends { page: number }>(
  verses: ScoreVerse[], rows: Row[],
): ScoreSlide<Row>[] {
  return verses.flatMap(({ lines, page, place }, index) => {
    const own = page === undefined ? rows : rows.filter((row) => row.page === page);
    const { before, inside, onPage } = place ?? placeOf(verses, index);
    // Every row has its own line: a song written out from start to end.
    const writtenOut = onPage === own.length;
    const start = inside + (writtenOut ? before : 0);
    const last = own.length - 1;
    const slides = own.length === 0 || writtenOut || lines.length <= own.length
      ? lines.map((line, i) => ({ lines: [line], row: own[Math.min(start + i, last)] ?? null }))
      : own.map((row, i) => ({
          lines: lines.slice(
            Math.ceil((i * lines.length) / own.length), Math.ceil(((i + 1) * lines.length) / own.length)),
          row,
        }));
    return slides
      .map((slide) => ({ text: slide.lines.filter((line) => line.trim()).join('\n'), row: slide.row }))
      .filter((slide) => slide.text);
  });
}

/** For each block of text, the index of the part of the score it came from:
 *  the one with the most lines in common. A block with new words only has its
 *  place in the text, if there are as many blocks as before. */
function matchBlocks(blocks: string[][], parts: string[][]): number[] {
  const sameCount = blocks.length === parts.length;
  let last = 0;
  return blocks.map((block, i) => {
    const shared = parts.map((part) => block.filter((line) => part.includes(line)).length);
    const most = Math.max(0, ...shared);
    if (sameCount && shared[i] === most) last = i;
    // The same chorus can be on several pages: take the next one from here.
    else if (most > 0) last = shared.indexOf(most, last) >= 0 ? shared.indexOf(most, last) : shared.indexOf(most);
    return last;
  });
}

const linesOf = (text: string) => text.split('\n').map((line) => line.trim()).filter(Boolean);

/** Put the lines back into the entries they had; new lines are entries of their own. */
function regroup(lines: string[], entries: string[]): string[] {
  const sizes = entries.map((entry) => linesOf(entry).length);
  const paired = sizes.length > 0 && sizes.every((size) => size === 2) && lines.length % 2 === 0;
  if (!paired && sizes.reduce((sum, size) => sum + size, 0) !== lines.length) return lines;
  const grouped: string[] = [];
  for (let at = 0, i = 0; at < lines.length; i += 1) {
    const size = paired ? 2 : sizes[i];
    grouped.push(lines.slice(at, at + size).join('\n'));
    at += size;
  }
  return grouped;
}

/** The text a person edited, sorted again like the score it came from. */
export function scoreFromText(text: string, read: ScoreText): ScoreText {
  const blocks = blocksOf(text);
  const { verses, pageTexts } = read;
  if (verses?.length) {
    const from = matchBlocks(blocks, verses.map((verse) => verse.lines.flatMap(linesOf)));
    return {
      pageTexts,
      verses: blocks.map((lines, i) => {
        const source = verses[from[i]];
        const inside = source.lines.findIndex((entry) => linesOf(entry).some((line) => lines.includes(line)));
        return {
          number: i + 1,
          lines: regroup(lines, source.lines),
          page: source.page,
          place: { ...placeOf(verses, from[i]), inside: Math.max(0, inside) },
        };
      }),
    };
  }
  const parts = pageTexts.length ? pageTexts : [{ text: '' }];
  const from = matchBlocks(blocks, parts.map((part) => linesOf(part.text)));
  const edited: PageText[] = [];
  blocks.forEach((lines, i) => {
    const text = lines.join('\n');
    if (i > 0 && from[i] === from[i - 1]) edited[edited.length - 1].text += `\n\n${text}`;
    else edited.push({ ...parts[from[i]], text });
  });
  return { verses: null, pageTexts: edited };
}
