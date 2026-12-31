// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Leo Song
/** What people do most, in the real pages. server.py stands in for the AI. */
import { expect, test as base, type Page } from '@playwright/test';
import { UI_TEXT } from '../src/hooks/useLanguage.ts';

const t = UI_TEXT.en;
const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true });
/** The pages put each label just before its field. */
const field = (page: Page, label: string) =>
  page.locator('label').getByText(label, { exact: true }).locator('xpath=following-sibling::*[1]');

const test = base.extend({
  page: async ({ page }, runTest) => {
    await page.addInitScript(() => sessionStorage.setItem('app.uiLanguage', '"en"'));
    const errors: Error[] = [];
    page.on('pageerror', (error) => errors.push(error));
    await runTest(page);
    expect(errors).toEqual([]);
  },
});

/** Downloads the slides and checks that they are a PowerPoint file (a ZIP archive). */
async function downloadSlides(page: Page) {
  const started = page.waitForEvent('download');
  await page.getByRole('button', { name: /Download/ }).click();
  const chunks: Buffer[] = [];
  for await (const chunk of await (await started).createReadStream()) chunks.push(chunk as Buffer);
  const file = Buffer.concat(chunks);
  expect(file.subarray(0, 2).toString()).toBe('PK');
  expect(file.length).toBeGreaterThan(10_000);
}

async function makeSlides(page: Page, title: string, lyrics: string) {
  await page.goto('/slides');
  await field(page, 'Chinese title').fill(title);
  await page.getByPlaceholder(t.lyrics.lyricsPlaceholder).fill(lyrics);
  await button(page, t.lyrics.previewParse).click();
  await button(page, t.lyrics.generatePpt).click();
  await expect(button(page, t.lyrics.regenerateSlides)).toBeEnabled();
}

test('makes slides from lyrics', async ({ page }) => {
  await makeSlides(page, 'Test song', 'First line of the song\nSecond line\n\nOther verse');
  await expect(page.getByText('Other verse').last()).toBeVisible();
  await downloadSlides(page);
});

test('reads a score of two pages, each verse with music from its own page', async ({ page }) => {
  await page.goto('/ocr');
  await page.locator('input[type=file]').setInputFiles({
    name: 'score.pdf', mimeType: 'application/pdf', buffer: Buffer.from('%PDF'),
  });
  await button(page, '截图').click();
  await button(page, 'Extract Lyrics').click();

  const music = page.getByAltText(/^Slide \d+ sheet$/);
  await expect(music).toHaveCount(4);
  await expect(page.getByText(/^\d\. /)).toHaveText([
    '1. Words of the first page', '2. with two rows of music',
    '3. Words of the second page', '4. with two rows as well',
  ]);
  // The second page is wider (server.py), so its pictures are too.
  await expect.poll(() => music.evaluateAll((all) =>
    all.map((image) => (image as HTMLImageElement).naturalWidth > 1000)))
    .toEqual([false, false, true, true]);

  await page.getByPlaceholder('Song title...').fill('Score');
  await button(page, 'Generate PPT').click();
  await downloadSlides(page);

  // The first verse again at the end, and new slides from that.
  const words = page.locator('textarea').first();
  await words.fill(`${await words.inputValue()}\n\nWords of the first page`);
  await page.getByRole('button', { name: /^Re-parse/ }).click();
  await expect(page.getByText(/^5\. /)).toHaveText('5. Words of the first page');
  await expect.poll(() => music.last().evaluate((image) => (image as HTMLImageElement).naturalWidth))
    .toBeLessThanOrEqual(1000);
  await button(page, 'Generate PPT').click();
  await downloadSlides(page);
});

test('a score that is added after the slides is part of the saved song', async ({ page }) => {
  await makeSlides(page, 'Song with score', 'First line');
  const made = page.waitForRequest('**/api/ppt/generate');
  await page.locator('input[accept*=pdf]').setInputFiles({
    name: 'score.pdf', mimeType: 'application/pdf', buffer: Buffer.from('%PDF'),
  });
  const sent = (await made).postDataJSON();
  expect(sent.sheet_session_id).toBeTruthy();
  expect(sent.input_snapshot.sheetSession).toBe(sent.sheet_session_id);
});

test('a reopened song is updated, or saved as a second one on request', async ({ page }) => {
  await makeSlides(page, 'Library song', 'Words with a mistake\nSecond line');
  const songs = page.getByRole('heading', { name: 'Library song' });
  const reopen = async () => {
    await page.goto('/songs');
    // Other tests add their songs to the same list.
    await songs.first().locator('xpath=ancestor::div[.//button][1]')
      .getByRole('button', { name: t.songs.resume }).click();
    await expect(button(page, t.lyrics.regenerateSlides).or(button(page, t.lyrics.generatePpt))
      .first()).toBeVisible();
  };
  const correct = async (lyrics: string) => {
    await page.getByPlaceholder(t.lyrics.lyricsPlaceholder).fill(lyrics);
    await page.getByRole('button', { name: /^Preview Slides/ }).click();
    const made = page.waitForResponse('**/api/ppt/generate');
    await button(page, t.lyrics.generatePpt).click();
    await made;
  };

  await reopen();
  await expect(page.getByPlaceholder(t.lyrics.lyricsPlaceholder)).toHaveValue('Words with a mistake\nSecond line');
  await correct('Words without a mistake\nSecond line');
  await page.goto('/songs');
  await expect(songs).toHaveCount(1);

  await reopen();
  await expect(page.getByPlaceholder(t.lyrics.lyricsPlaceholder)).toHaveValue('Words without a mistake\nSecond line');
  await page.getByLabel(t.songs.saveAsNew('Library song')).check();
  await correct('Another version\nSecond line');
  await page.goto('/songs');
  await expect(songs).toHaveCount(2);
});

test('another provider in Settings does not get the model name of the last one', async ({ page }) => {
  await page.goto('/templates');
  await page.getByRole('button', { name: t.templates.modeAPI }).click();
  const model = field(page, t.templates.textModel);
  await field(page, t.templates.textProvider).selectOption('gemini');
  await model.fill('gemini-x');
  await field(page, t.templates.textProvider).selectOption('openai');
  await expect(model).toHaveValue('');
  await button(page, t.templates.save).last().click();

  await page.goto('/slides');
  await page.getByPlaceholder(t.lyrics.lyricsPlaceholder).fill('奇异恩典');
  await button(page, t.lyrics.addTranslation).click();
  // The stand-in answers with the name of the model it was asked for.
  await expect(page.getByPlaceholder(t.lyrics.translationPlaceholder)).toHaveValue(/^Answer of gpt-/);
});
