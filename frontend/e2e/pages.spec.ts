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
  await makeSlides(page, 'Song with score', 'Frist line');
  let read = () => {};
  const waiting = new Promise<void>((resolve) => { read = resolve; });
  await page.route('**/api/sheet/analyze', async (route) => { await waiting; await route.continue(); });
  const reading = page.waitForRequest('**/api/sheet/analyze');
  await page.locator('input[accept*=pdf]').setInputFiles({
    name: 'score.pdf', mimeType: 'application/pdf', buffer: Buffer.from('%PDF'),
  });
  await reading;
  await page.getByPlaceholder(t.lyrics.lyricsPlaceholder).fill('First line'); // corrected meanwhile
  const made = page.waitForRequest('**/api/ppt/generate');
  read();
  const sent = (await made).postDataJSON();
  expect(sent.sheet_session_id).toBeTruthy();
  expect(sent.input_snapshot.sheetSession).toBe(sent.sheet_session_id);
  expect(sent.slides).toMatchObject([{ text: 'First line' }]);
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

test('a Word song that does not fit into the storage of the browser is not lost silently', async ({ page }) => {
  const song = {
    song_number: '1', title_zh: '奇异恩典', title_en: 'Amazing Grace', collection_zh: '', collection_en: '',
    sections: [{ id: 'verse-1', kind: 'verse', number: 1, zh_lines: ['奇异恩典'], en_lines: ['Amazing grace'] }],
    sequence: [], warnings: [], candidate_layouts: [], unresolved_fragments: [], ignored_fragment_ids: [],
    layout_kind: 'language_blocks', confidence: 1, has_blocking_errors: false, requires_confirmation: false,
  };
  await page.route('**/api/lyrics/import-docx', (route) => route.fulfill({ json: song }));
  await page.goto('/lyrics');
  await page.evaluate(() => {
    for (let size = 4_000_000, i = 0; size >= 1; i += 1) {
      try { sessionStorage.setItem(`full${i}`, 'x'.repeat(size)); } catch { size = Math.floor(size / 2); }
    }
  });
  await page.locator('input[type=file]').setInputFiles({
    name: 'song.docx', mimeType: 'application/octet-stream', buffer: Buffer.from('PK'),
  });
  await page.getByRole('button', { name: 'Send to Slides' }).click();
  await expect(page.getByText(/too little storage left, so this song was not sent/)).toBeVisible();
});

test('a reopened song takes the backdrop that is chosen in Settings', async ({ page }) => {
  await page.goto('/templates');
  await page.evaluate(() => sessionStorage.setItem('lyrics.paddingStyle', '"light"'));
  const own = () => page.evaluate(() => sessionStorage.getItem('lyrics.paddingStyle'));
  await button(page, t.templates.save).first().click();
  expect(await own()).toBe('"light"'); // another setting was saved
  await page.getByRole('button', { name: t.templates.paddingStyleDark }).click();
  await button(page, t.templates.save).first().click();
  expect(await own()).toBeNull();
});

test('the pages to check are named beside the lyrics until these are replaced', async ({ page }) => {
  await page.goto('/about');
  await page.evaluate(() => {
    sessionStorage.setItem('worshipVideo.lyrics', JSON.stringify('One\nTwo'));
    sessionStorage.setItem('worshipVideo.pagesToCheck',
      JSON.stringify({ plain_pages: [2], empty_pages: [], count: 3 }));
  });
  await page.goto('/worship-video');
  const lyrics = page.locator('textarea').first();
  const notice = page.getByText(t.ocr.checkPages.replace('{pages}', '2'));
  await lyrics.fill('One\nTwo\nThree\nFour\nFive');
  await expect(notice).toBeVisible();
  await lyrics.fill('Another song');
  await expect(notice).toHaveCount(0);
});

test('a saved video reopens for editing', async ({ page }) => {
  // server.py plants a finished analysis and its library row with the real code.
  const title = 'E2E planted video';
  const lyrics = 'First verse line\nSecond verse line\n\nOther verse line';
  const planted = await page.request.post('/e2e/plant-video', { form: { title, lyrics } });
  expect(planted.ok()).toBeTruthy();

  await page.goto('/songs');
  // Other tests add their songs to the same list.
  await page.getByRole('heading', { name: title }).locator('xpath=ancestor::div[.//button][1]')
    .getByRole('button', { name: t.songs.resume }).click();

  // The saved song comes back, and "Edit video" works after reopening,
  // not only right after a render.
  await expect(page.locator('textarea').first()).toHaveValue(lyrics);
  const editVideo = button(page, t.worshipVideo.editVideo);
  await expect(editVideo).toBeEnabled();
  await editVideo.click();
  await expect(page.getByText('渲染前歌词校准')).toBeVisible();
});

test('using a model saves the other unsaved choices too', async ({ page }) => {
  // Nothing chosen automatically, so Settings offers what is installed.
  await page.route('**/api/llm/ollama-models', (route) => route.fulfill({
    json: {
      available: true, text: ['small-text:latest'], vision: ['small-vision:latest'],
      installed: [
        { name: 'small-text:latest', min_gb: 4 },
        { name: 'small-vision:latest', min_gb: 4 },
      ],
      recommended: 'small-text:latest', memory_gb: 16,
      automatic: { text: '', vision: '' },
    },
  }));
  await page.goto('/templates');
  await field(page, t.templates.visionModel).selectOption('small-vision:latest'); // unsaved for now
  await button(page, t.templates.useThisModel).first().click(); // the text model
  await page.reload();
  await expect(field(page, t.templates.textModel)).toHaveValue('small-text:latest');
  await expect(field(page, t.templates.visionModel)).toHaveValue('small-vision:latest');
});
