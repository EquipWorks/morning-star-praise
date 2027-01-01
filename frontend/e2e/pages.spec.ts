// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Leo Song
/** What people do most, in the real pages. server.py stands in for the AI. */
import { execSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import path from 'node:path';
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
  await generateAndKeep(page, t.lyrics.generatePpt);
  await expect(button(page, t.lyrics.regenerateSlides)).toBeEnabled();
}

/** Clicks Generate and lets the save finish before the test moves on: a
 *  navigation while the request is in the air cancels it, and the page only
 *  remembers the saved entry once the answer arrives. */
async function generateAndKeep(page: Page, name: string = 'Generate PPT') {
  await Promise.all([
    page.waitForResponse('**/api/ppt/generate'),
    button(page, name).click(),
  ]);
}

/** A Word import with nothing to resolve and no warnings. */
const wordSong = {
  song_number: '1', title_zh: '奇异恩典', title_en: 'Amazing Grace', collection_zh: '', collection_en: '',
  sections: [{ id: 'verse-1', kind: 'verse', number: 1, zh_lines: ['奇异恩典'], en_lines: ['Amazing grace'] }],
  sequence: [], warnings: [], candidate_layouts: [], unresolved_fragments: [], ignored_fragment_ids: [],
  layout_kind: 'language_blocks', confidence: 1, has_blocking_errors: false, requires_confirmation: false,
};

test('makes slides from lyrics', async ({ page }) => {
  await makeSlides(page, 'Test song', 'First line of the song\nSecond line\n\nOther verse');
  await expect(page.getByText('Other verse').last()).toBeVisible();
  await downloadSlides(page);
});

test('regenerating needs a song name, like generating does', async ({ page }) => {
  await makeSlides(page, 'Titled song', 'First line\n\nSecond verse');
  const regenerate = button(page, t.lyrics.regenerateSlides);
  await expect(regenerate).toBeEnabled();
  await field(page, 'Chinese title').fill('');
  await expect(regenerate).toBeDisabled();
  await field(page, 'Chinese title').fill('Titled again');
  await expect(regenerate).toBeEnabled();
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

test('re-parse joins the lines by the limit when no rows of music were found', async ({ page }) => {
  // No staff on the score: the analysis finds no crops.
  await page.route('**/api/sheet/analyze', (route) => route.fulfill({
    json: { session_id: 'none', pages: 0, system_count: 0, detected_staffs: 0, crops: [] },
  }));
  await page.goto('/ocr');
  await page.locator('input[type=file]').setInputFiles({
    name: 'plain.pdf', mimeType: 'application/pdf', buffer: Buffer.from('%PDF'),
  });
  await button(page, 'Extract Lyrics').click();
  const reparse = page.getByRole('button', { name: /^Re-parse/ });
  await expect(reparse).toHaveText('Re-parse (4 slides)'); // one slide per line for now
  // The person retypes the song: eight lines, and no music to split by.
  await page.locator('textarea').first().fill('one\ntwo\nthree\nfour\nfive\nsix\nseven\neight');
  await reparse.click();
  // Joined by the line limit (6 per slide), not one line per slide.
  await expect(reparse).toHaveText('Re-parse (2 slides)');
});

test('the same song stays one entry; a different song under the same name is its own', async ({ page }) => {
  const title = 'Counted song';
  await page.goto('/ocr');
  await page.locator('input[type=file]').setInputFiles({
    name: 'counted.pdf', mimeType: 'application/pdf', buffer: Buffer.from('%PDF'),
  });
  await button(page, '截图').click();
  await button(page, 'Extract Lyrics').click();
  const words = page.locator('textarea').first();
  await expect(words).not.toHaveValue('');
  await page.getByPlaceholder('Song title...').fill(title);
  await generateAndKeep(page);
  await page.goto('/songs');
  await expect(page.getByRole('heading', { name: title, exact: true })).toHaveCount(1);

  // The same words again update that entry; they do not add one.
  await page.goto('/ocr');
  await page.getByRole('button', { name: /^Re-parse/ }).click();
  await generateAndKeep(page);
  await page.goto('/songs');
  await expect(page.getByRole('heading', { name: title, exact: true })).toHaveCount(1);

  // The same name but other words is another song: it gets its own entry.
  await page.goto('/ocr');
  await words.fill('Completely different words\nFor this test only');
  await page.getByRole('button', { name: /^Re-parse/ }).click();
  await generateAndKeep(page);
  await page.goto('/songs');
  await expect(page.getByRole('heading', { name: title, exact: true })).toHaveCount(2);

  // The same name with one shared line is another song too: the line the two
  // songs have in common (an ending such as 阿们) must not overwrite either.
  await page.goto('/ocr');
  await words.fill('Completely different words\nOne shared ending');
  await page.getByRole('button', { name: /^Re-parse/ }).click();
  await generateAndKeep(page);
  await page.goto('/songs');
  await expect(page.getByRole('heading', { name: title, exact: true })).toHaveCount(3);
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

test('a score analysis that arrives after the song changed is dropped', async ({ page }) => {
  await makeSlides(page, 'Song changed while read', 'First verse');
  const generates: string[] = [];
  page.on('request', (request) => {
    if (new URL(request.url()).pathname === '/api/ppt/generate') generates.push(request.url());
  });
  // Reading the score is slow. While it is being read, the person gives up
  // on the song and makes a different one.
  let release = () => {};
  const held = new Promise<void>((resolve) => { release = resolve; });
  await page.route('**/api/sheet/analyze', async (route) => { await held; await route.continue(); });
  const reading = page.waitForRequest('**/api/sheet/analyze');
  await page.locator('input[accept*=pdf]').setInputFiles({
    name: 'score.pdf', mimeType: 'application/pdf', buffer: Buffer.from('%PDF'),
  });
  await reading;
  await field(page, 'Chinese title').fill('Song made after');
  await page.getByPlaceholder(t.lyrics.lyricsPlaceholder).fill('Words of another song');
  const made = page.waitForResponse('**/api/ppt/generate');
  await button(page, t.lyrics.regenerateSlides).click();
  await made;
  release();
  // The late analysis must not generate by itself for the new song: only the
  // one the person asked for is made.
  const late = page
    .waitForRequest('**/api/ppt/generate', { timeout: 2_000 })
    .then(() => true, () => false);
  expect(await late).toBe(false);
  expect(generates).toHaveLength(1);
});

test('a score analysis that arrives after the person left the page is dropped', async ({ page }) => {
  await makeSlides(page, 'Song left while read', 'First verse');
  const generates: string[] = [];
  page.on('request', (request) => {
    if (new URL(request.url()).pathname === '/api/ppt/generate') generates.push(request.url());
  });
  // Reading the score is slow. While it is being read, the person goes to
  // another page the way they would: through the navigation, not a reload.
  let release = () => {};
  const held = new Promise<void>((resolve) => { release = resolve; });
  await page.route('**/api/sheet/analyze', async (route) => { await held; await route.continue(); });
  const reading = page.waitForRequest('**/api/sheet/analyze');
  await page.locator('input[accept*=pdf]').setInputFiles({
    name: 'score.pdf', mimeType: 'application/pdf', buffer: Buffer.from('%PDF'),
  });
  await reading;
  await page.locator('a[href="/songs"]').click();
  release();
  // The late analysis must not generate by itself for a page nobody sees:
  // nothing is generated once the person has left.
  const late = page
    .waitForRequest('**/api/ppt/generate', { timeout: 2_000 })
    .then(() => true, () => false);
  expect(await late).toBe(false);
  expect(generates).toHaveLength(0);
});

test('lyrics copies saved by older versions can be seen and deleted', async ({ page }) => {
  // The Slides page no longer makes new copies in the old table.
  await makeSlides(page, 'No legacy save button', 'First line');
  await expect(button(page, 'Save to Songs Library')).toHaveCount(0);

  // An older version of the app left a copy behind in the old table.
  const title = 'Legacy lyrics copy';
  await page.goto('/songs');
  const status = await page.evaluate(async (name) => {
    const res = await fetch('/api/songs', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ title: name, lyrics: 'Old words of a song', language: 'en', source: 'text' }),
    });
    return res.status;
  }, title);
  expect(status).toBe(200);

  const row = page.locator('div.rounded-lg').filter({
    has: page.getByRole('heading', { name: title, exact: true }),
  });
  await expect(row).toHaveCount(1);
  await row.getByRole('button', { name: t.songs.legacyShow }).click();
  await expect(row.getByText('Old words of a song')).toBeVisible();

  page.once('dialog', (dialog) => dialog.accept());
  await row.getByRole('button', { name: t.songs.delete, exact: true }).click();
  await expect(page.getByRole('heading', { name: title, exact: true })).toHaveCount(0);
});

test('a reopened song is updated, or saved as a second one on request', async ({ page }) => {
  // The pages ask before work is replaced. The work here is the song the test
  // is working on, so the test answers yes — whenever the question comes.
  page.on('dialog', (dialog) => dialog.accept());
  // The same title updates only when at least two thirds of the lines are
  // shared, so the song here has three lines: fixing one keeps it the same.
  await makeSlides(page, 'Library song', 'Words with a mistake\nSecond line\nThird line');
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
  await expect(page.getByPlaceholder(t.lyrics.lyricsPlaceholder)).toHaveValue('Words with a mistake\nSecond line\nThird line');
  await correct('Words without a mistake\nSecond line\nThird line');
  await page.goto('/songs');
  await expect(songs).toHaveCount(1);

  await reopen();
  await expect(page.getByPlaceholder(t.lyrics.lyricsPlaceholder)).toHaveValue('Words without a mistake\nSecond line\nThird line');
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
  const visionModel = field(page, t.templates.visionModel);
  await field(page, t.templates.visionProvider).selectOption('gemini');
  await visionModel.fill('gemini-v');
  await field(page, t.templates.visionProvider).selectOption('openai');
  await expect(visionModel).toHaveValue('');
  await button(page, t.templates.save).last().click();

  await page.goto('/slides');
  await page.getByPlaceholder(t.lyrics.lyricsPlaceholder).fill('奇异恩典');
  await button(page, t.lyrics.addTranslation).click();
  // The stand-in answers with the name of the model it was asked for.
  await expect(page.getByPlaceholder(t.lyrics.translationPlaceholder)).toHaveValue(/^Answer of gpt-/);
});

test('a Word song that does not fit into the storage of the browser is not lost silently', async ({ page }) => {
  await page.route('**/api/lyrics/import-docx', (route) => route.fulfill({ json: wordSong }));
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

test('a Word song asks before it replaces the unsaved work on the Slides page', async ({ page }) => {
  await page.route('**/api/lyrics/import-docx', (route) => route.fulfill({ json: wordSong }));
  await page.goto('/lyrics');
  await page.locator('input[type=file]').setInputFiles({
    name: 'song.docx', mimeType: 'application/octet-stream', buffer: Buffer.from('PK'),
  });
  const send = button(page, 'Send to Slides');
  await expect(send).toBeEnabled();
  // The Slides page holds work that was never saved.
  await page.evaluate(() => sessionStorage.setItem('lyrics.lyrics', '"Words already on the Slides page"'));

  const asked: string[] = [];
  let accept = false;
  page.on('dialog', (dialog) => {
    asked.push(dialog.message());
    if (accept) dialog.accept(); else dialog.dismiss();
  });
  // No answer given: the browser closes the question, and the song stays here.
  await send.click();
  await expect.poll(() => asked).toHaveLength(1);
  await expect(page).toHaveURL(/\/lyrics/);
  // Answering yes sends the song to the Slides page.
  accept = true;
  await send.click();
  await expect(page).toHaveURL(/\/slides/);
  await expect(field(page, 'Chinese title')).toHaveValue('奇异恩典');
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

test('a doubtful analysis says what to check, in both languages, also when reopened', async ({ page }) => {
  const title = 'E2E doubtful video';
  const lyrics = [
    'Amazing grace how sweet the sound\nthat saved a wretch like me',
    'Through many dangers toils and snares\nI have already come',
    'My chains are gone I have been set free\nmy God my Savior has ransomed me',
  ];
  // The second verse is not heard, and hardly a word of the third is.
  const heard = `${lyrics[0]} my chains we saw some houses built from sticks and straw has ransomed`;
  const planted = await page.request.post('/e2e/plant-video', {
    form: { title, lyrics: lyrics.join('\n\n'), heard } });
  const { analysis_id: analysis } = await planted.json() as { analysis_id: string };
  const { plan } = await (await page.request.get(`/api/videos/analyses/${analysis}/plan`)).json() as {
    plan: { chunk_stanza_idx: number[]; weak_slides: number[] } };
  expect(plan.chunk_stanza_idx).toEqual([0, 2]);
  expect(plan.weak_slides).toEqual([1]);

  await resumeSong(page, title);
  await expect(page.getByText(t.worshipVideo.doubts.title)).toBeVisible();
  for (const [language, other] of [['en', 'zh'], ['zh', 'en']] as const) {
    await page.addInitScript((value) => sessionStorage.setItem('app.uiLanguage', JSON.stringify(value)), language);
    await page.reload();
    const text = UI_TEXT[language].worshipVideo;
    const notice = page.getByRole('status').filter({ hasText: text.doubts.title });
    await expect(notice).toContainText(text.doubts.missing(2, 'Through many dangers toils and snares'));
    await expect(notice).toContainText(text.doubts.weak('2'));
    await expect(page.getByText(text.analyzedHint(2))).toHaveCount(0);
    await expect(page.getByText(UI_TEXT[other].worshipVideo.doubts.title)).toHaveCount(0);
  }
  await button(page, '清除当前内容').click();
  await expect(page.getByRole('status')).toHaveCount(0);
});

test('a video whose words were all heard has no notice', async ({ page }) => {
  const title = 'E2E certain video';
  await plantVideo(page, title);
  await resumeSong(page, title);
  await expect(page.getByText(t.worshipVideo.analyzedSlidesHeading(2))).toBeVisible();
  await expect(page.getByRole('status')).toHaveCount(0);
});

// --- Video timing: what a corrected timing leaves behind ---------------------

/** The video lyrics every timing test plants. With the stand-in transcribe
 *  (one word per second) the two verses start at 0 s and 8 s. */
const videoLyrics = 'First verse line here\nSecond verse line here\n\nOther verse line here';

/** Opens a saved video the way a person does: Songs Library, then Resume. */
async function resumeSong(page: Page, title: string) {
  await page.goto('/songs');
  await page.getByRole('heading', { name: title, exact: true }).locator('xpath=ancestor::div[.//button][1]')
    .getByRole('button', { name: t.songs.resume }).click();
}

/** Opens the timing editor of the resumed video. */
async function openEditor(page: Page) {
  await button(page, t.worshipVideo.editVideo).click();
  await expect(page.getByText('渲染前歌词校准')).toBeVisible();
}

/** One timing input per lyric chunk, in order. */
const timingInputs = (page: Page) =>
  page.locator('div[class*="max-h-[32rem]"] input[type="number"]');

/** The sung_start values stored for one analysis, in order. */
async function sungStarts(page: Page, analysisId: string): Promise<number[]> {
  const resp = await page.request.get(`/api/videos/analyses/${analysisId}/plan`);
  expect(resp.ok()).toBeTruthy();
  const body = (await resp.json()) as { plan: { timed: { sung_start: number }[] } };
  return body.plan.timed.map((tc) => tc.sung_start);
}

/** The Songs Library rows of one video title, newest first. */
async function libraryRows(page: Page, title: string) {
  const resp = await page.request.get(`/api/library?search=${encodeURIComponent(title)}&item_type=video`);
  expect(resp.ok()).toBeTruthy();
  return (await resp.json()) as { id: number; analysis_id: string | null; created_at: string | null }[];
}

/** The editor's Generate button, before and after the first render. */
const generateVideo = (page: Page) =>
  page.getByRole('button', { name: /^按当前(校准生成视频|调整重新生成)$/ });

/** Clicks the editor's Generate button; returns the request payload and the job. */
async function renderVideo(page: Page) {
  const req = page.waitForRequest('**/api/videos/rerender');
  const res = page.waitForResponse('**/api/videos/rerender');
  await generateVideo(page).click();
  const payload = JSON.parse((await req).postData() ?? '') as Record<string, unknown>;
  const job = (await (await res).json()) as { job_id: string; analysis_id: string };
  return { payload, job };
}

/** Waits until the render job is done and returns its final status. */
async function doneJob(page: Page, jobId: string) {
  await expect
    .poll(async () => {
      const resp = await page.request.get(`/api/videos/job/${jobId}`);
      expect(resp.ok()).toBeTruthy();
      return ((await resp.json()) as { status: string }).status;
    }, { timeout: 20_000 })
    .toBe('done');
  const resp = await page.request.get(`/api/videos/job/${jobId}`);
  return (await resp.json()) as {
    status: string; analysis_id: string | null; library_id: number | null;
  };
}

/** Waits until the render job failed and returns its final status. */
async function failedJob(page: Page, jobId: string) {
  await expect
    .poll(async () => {
      const resp = await page.request.get(`/api/videos/job/${jobId}`);
      expect(resp.ok()).toBeTruthy();
      return ((await resp.json()) as { status: string }).status;
    }, { timeout: 20_000 })
    .toBe('failed');
  const resp = await page.request.get(`/api/videos/job/${jobId}`);
  return (await resp.json()) as {
    status: string; error: string | null; analysis_id: string | null;
  };
}

test('a corrected timing is stored and waits when the video is reopened', async ({ page }) => {
  const title = 'E2E timing stored';
  const planted = await page.request.post('/e2e/plant-video', { form: { title, lyrics: videoLyrics } });
  expect(planted.ok()).toBeTruthy();
  const { analysis_id: original, library_id: first } =
    (await planted.json()) as { analysis_id: string; library_id: number };

  // The analysis starts with the timing the words were given at.
  expect(await sungStarts(page, original)).toEqual([0, 8]);

  await resumeSong(page, title);
  await expect(page.locator('textarea').first()).toHaveValue(videoLyrics);
  await openEditor(page);
  await expect(timingInputs(page)).toHaveCount(2);
  await expect(timingInputs(page).nth(0)).toHaveValue('0.00');
  await expect(timingInputs(page).nth(1)).toHaveValue('8.00');

  // Correct the first chunk's start and generate: the correction is stored.
  await timingInputs(page).nth(0).fill('9.5');
  const { job } = await renderVideo(page);
  await doneJob(page, job.job_id);

  // The corrected timing is stored on the analysis the entry now owns, and
  // the page goes on with it: the editor shows the stored timing.
  expect(await sungStarts(page, job.analysis_id)).toEqual([9.5, 8]);
  await expect(timingInputs(page).nth(0)).toHaveValue('9.50');
  // The original analysis keeps its timing.
  expect(await sungStarts(page, original)).toEqual([0, 8]);
  // The entry points at the analysis that now holds the correction.
  const rows = await libraryRows(page, title);
  expect(rows).toHaveLength(1);
  expect(rows[0].id).toBe(first);
  expect(rows[0].analysis_id).toBe(job.analysis_id);

  // Reopening the video in a fresh session still has the correction.
  const browser = page.context().browser();
  if (!browser) throw new Error('no browser to open a fresh session with');
  const fresh = await browser.newContext();
  try {
    await fresh.addInitScript(() => { window.sessionStorage.setItem('app.uiLanguage', '"en"'); });
    const freshPage = await fresh.newPage();
    await resumeSong(freshPage, title);
    await button(freshPage, t.worshipVideo.editVideo).click();
    await expect(freshPage.locator('div[class*="max-h-[32rem]"] input[type="number"]').nth(0))
      .toHaveValue('9.50');
  } finally {
    await fresh.close();
  }
});

test('a video saved as a second version keeps both timings', async ({ page }) => {
  const title = 'E2E two versions';
  const planted = await page.request.post('/e2e/plant-video', { form: { title, lyrics: videoLyrics } });
  expect(planted.ok()).toBeTruthy();
  const { analysis_id: original, library_id: first } =
    (await planted.json()) as { analysis_id: string; library_id: number };

  await resumeSong(page, title);
  await openEditor(page);
  const asNew = page.getByLabel(t.songs.saveAsNew(title));
  await asNew.check();

  // First change, saved as a new song: a second entry appears.
  await timingInputs(page).nth(0).fill('9.5');
  const firstRender = await renderVideo(page);
  await doneJob(page, firstRender.job.job_id);

  // Two entries: the first keeps its timing, the second has the change.
  let rows = await libraryRows(page, title);
  expect(rows).toHaveLength(2);
  const [newest, oldest] = rows;
  expect(oldest.id).toBe(first);
  expect(newest.id).not.toBe(first);
  expect(await sungStarts(page, original)).toEqual([0, 8]);
  expect(await sungStarts(page, newest.analysis_id as string)).toEqual([9.5, 8]);

  // The checkbox cleared itself after the successful render, and the page
  // goes on with the new entry's analysis.
  await expect(asNew).not.toBeChecked();
  await expect(timingInputs(page).nth(0)).toHaveValue('9.50');
  await expect(timingInputs(page).nth(1)).toHaveValue('8.00');

  // Second change: updates the new entry in place — still two entries.
  await timingInputs(page).nth(1).fill('11');
  const secondRender = await renderVideo(page);
  const secondDone = await doneJob(page, secondRender.job.job_id);
  expect(secondDone.library_id).toBe(newest.id);

  rows = await libraryRows(page, title);
  expect(rows).toHaveLength(2);
  expect(await sungStarts(page, original)).toEqual([0, 8]);
  expect(await sungStarts(page, secondDone.analysis_id as string)).toEqual([9.5, 11]);
});

test('two tabs on one video keep their own timings', async ({ page }) => {
  const title = 'E2E two tabs';
  const planted = await page.request.post('/e2e/plant-video', { form: { title, lyrics: videoLyrics } });
  expect(planted.ok()).toBeTruthy();
  const { analysis_id: original, library_id: first } =
    (await planted.json()) as { analysis_id: string; library_id: number };
  expect(original).toBeTruthy();

  // Tab A opens the saved video.
  await resumeSong(page, title);
  await expect(page.locator('textarea').first()).toHaveValue(videoLyrics);

  // Tab B opens the same video in another tab: its own session storage.
  const pageB = await page.context().newPage();
  const errorsB: Error[] = [];
  pageB.on('pageerror', (error) => errorsB.push(error));
  await pageB.addInitScript(() => { window.sessionStorage.setItem('app.uiLanguage', '"en"'); });
  await resumeSong(pageB, title);
  await expect(pageB.locator('textarea').first()).toHaveValue(videoLyrics);

  // The version both tabs opened with.
  const rows = await libraryRows(page, title);
  expect(rows).toHaveLength(1);
  const t1 = rows[0].created_at;
  expect(t1).toBeTruthy();

  // A whole second passes, so tab A's update changes the version.
  await page.waitForTimeout(1400);

  // Tab A corrects the first chunk and renders: its entry updates in place.
  await openEditor(page);
  await timingInputs(page).nth(0).fill('9.5');
  const a = await renderVideo(page);
  expect(a.payload.expected_updated_at).toBe(t1);
  await doneJob(page, a.job.job_id);

  // Tab B still holds the old version: its render is kept as a second entry.
  await openEditor(pageB);
  await timingInputs(pageB).nth(0).fill('11');
  const b = await renderVideo(pageB);
  expect(b.payload.expected_updated_at).toBe(t1);
  await doneJob(pageB, b.job.job_id);

  // Tab A's correction updates the entry it opened in place; tab B still
  // holds the old version, so its render is kept as a second entry. Each
  // entry keeps its own timing (the list order of the two can vary within
  // the same second, so find them by id).
  const rowsAfter = await libraryRows(page, title);
  expect(rowsAfter).toHaveLength(2);
  const updatedRow = rowsAfter.find((row) => row.id !== first);
  const originalRow = rowsAfter.find((row) => row.id === first);
  expect(updatedRow?.id).toBeTruthy();
  expect(originalRow?.id).toBe(first);
  expect(await sungStarts(page, originalRow?.analysis_id as string)).toEqual([9.5, 8]);
  expect(await sungStarts(page, updatedRow?.analysis_id as string)).toEqual([11, 8]);

  // Only tab B saw the notice; opening a new video clears it there.
  await expect(pageB.getByText(t.songs.replacedNotice)).toBeVisible();
  await expect(page.getByText(t.songs.replacedNotice)).toHaveCount(0);
  await button(pageB, t.worshipVideo.newVideo).click();
  await expect(pageB.getByText(t.songs.replacedNotice)).toHaveCount(0);
  expect(errorsB).toEqual([]);
});

test('a failed render keeps the corrected timing on the page', async ({ page }) => {
  const title = 'E2E failed render';
  const fail = await page.request.post('/e2e/fail-render', { form: { title } });
  expect(fail.ok()).toBeTruthy();
  const planted = await page.request.post('/e2e/plant-video', { form: { title, lyrics: videoLyrics } });
  expect(planted.ok()).toBeTruthy();
  const { analysis_id: original, library_id: first } =
    (await planted.json()) as { analysis_id: string; library_id: number };

  await resumeSong(page, title);
  await openEditor(page);
  await timingInputs(page).nth(0).fill('9.5');
  const { job } = await renderVideo(page);
  const failed = await failedJob(page, job.job_id);
  expect(failed.status).toBe('failed');
  expect(failed.error).toContain('asked to fail');

  // The failure is shown, and the correction stays on the page.
  await expect(page.getByText('the render of E2E failed render was asked to fail')).toBeVisible();
  await expect(timingInputs(page).nth(0)).toHaveValue('9.50');

  // No stored timing changed: the entry still owns the original analysis.
  expect(await sungStarts(page, original)).toEqual([0, 8]);
  const rows = await libraryRows(page, title);
  expect(rows).toHaveLength(1);
  expect(rows[0].id).toBe(first);
  expect(rows[0].analysis_id).toBe(original);

  // The failed job still names the analysis it worked on; the copy it made
  // kept the timing the words were given at, because nothing was persisted.
  expect(failed.analysis_id).toBeTruthy();
  expect(await sungStarts(page, failed.analysis_id as string)).toEqual([0, 8]);
});

// --- A render moves the page to another analysis -----------------------------

async function plantVideo(page: Page, title: string, snapshot: Record<string, unknown> = {}) {
  const resp = await page.request.post('/e2e/plant-video', {
    form: { title, lyrics: videoLyrics, snapshot: JSON.stringify(snapshot) },
  });
  expect(resp.ok()).toBeTruthy();
  return (await resp.json()) as { analysis_id: string; library_id: number };
}

/** Opens a saved video without loading the app again, as a person does. */
async function resumeInApp(page: Page, title: string) {
  await page.getByRole('link', { name: 'Songs', exact: true }).click();
  await page.getByRole('heading', { name: title, exact: true })
    .locator('xpath=ancestor::div[.//button][1]')
    .getByRole('button', { name: t.songs.resume }).click();
}

/** Accepts the questions of the page and keeps them, to see whether it asked. */
function acceptQuestions(page: Page): string[] {
  const asked: string[] = [];
  page.on('dialog', (dialog) => { asked.push(dialog.message()); void dialog.accept(); });
  return asked;
}

/** Renders and waits until the page has the result. */
async function renderToEnd(page: Page) {
  const made = await renderVideo(page);
  const done = await doneJob(page, made.job.job_id);
  await expect(generateVideo(page)).toBeEnabled();
  return { ...made, done };
}

/** Chooses a background for one slide in the editor; returns its id and file. */
async function chooseBackground(page: Page, slide: number, nth: number) {
  await page.getByRole('button', { name: '更换背景', exact: true }).nth(slide).click();
  const tile = page.locator('div.fixed button.group').nth(nth);
  const name = (await tile.locator('span').first().textContent()) ?? '';
  await tile.click();
  const all = (await (await page.request.get('/api/backgrounds')).json()) as
    { id: number; name: string; filename: string }[];
  const chosen = all.find((bg) => (bg.name || bg.filename) === name);
  if (!chosen) throw new Error(`no background named ${name}`);
  return chosen;
}

/** The files the last render of a title used: the title page, then each slide. */
async function renderedBackgrounds(page: Page, title: string) {
  const resp = await page.request.get(`/e2e/backgrounds?title=${encodeURIComponent(title)}`);
  return (await resp.json()) as string[];
}

/** Another window saves the entry, so the page here holds an old version. */
async function changeElsewhere(page: Page, title: string, id: number, analysisId: string) {
  await page.waitForTimeout(1100); // the versions of the stand-in database are whole seconds
  const resp = await page.request.post('/api/videos/rerender', { data: {
    analysis_id: analysisId, title, library_id: id, input_snapshot: { title, lyrics: videoLyrics },
  } });
  await doneJob(page, ((await resp.json()) as { job_id: string }).job_id);
}

test('the first video keeps its timing after a second version was saved', async ({ page }) => {
  const asked = acceptQuestions(page);
  const title = 'E2E first of two';
  const { library_id: first } = await plantVideo(page, title);
  await resumeSong(page, title);
  await openEditor(page);
  await timingInputs(page).nth(0).fill('6');
  await renderToEnd(page);

  await page.getByLabel(t.songs.saveAsNew(title)).check();
  await page.getByLabel('中文歌名').last().fill(`${title}, again`);
  await timingInputs(page).nth(0).fill('7.5');
  const second = await renderToEnd(page);
  expect(second.done.library_id).not.toBe(first);

  // The first one shows its own timing, and Generate leaves it that way.
  await resumeInApp(page, title);
  await openEditor(page);
  await expect(timingInputs(page).nth(0)).toHaveValue('6.00');
  const again = await renderToEnd(page);
  expect(again.payload.timing_overrides).toEqual([]);
  expect(again.done.library_id).toBe(first);
  expect(await sungStarts(page, again.done.analysis_id as string)).toEqual([6, 8]);
  expect(await sungStarts(page, second.done.analysis_id as string)).toEqual([7.5, 8]);

  // Everything was saved, so no question was needed.
  expect(asked).toEqual([]);
});

test('a background chosen for one slide stays through renders and reopening', async ({ page }) => {
  const asked = acceptQuestions(page);
  const title = 'E2E slide background';
  await plantVideo(page, title);
  await resumeSong(page, title);
  await openEditor(page);
  const chosen = await chooseBackground(page, 1, 5);
  await timingInputs(page).nth(0).fill('6');
  await renderToEnd(page);
  expect((await renderedBackgrounds(page, title))[2]).toBe(chosen.filename);

  await timingInputs(page).nth(0).fill('6.5');
  await renderToEnd(page);
  expect((await renderedBackgrounds(page, title))[2]).toBe(chosen.filename);

  await resumeInApp(page, title);
  await openEditor(page);
  await timingInputs(page).nth(0).fill('7');
  await renderToEnd(page);
  expect((await renderedBackgrounds(page, title))[2]).toBe(chosen.filename);
  expect(asked).toEqual([]);
});

test('a slide background saved by an earlier version is read', async ({ page }) => {
  const all = (await (await page.request.get('/api/backgrounds')).json()) as
    { id: number; filename: string }[];
  const title = 'E2E earlier background';
  // Kept under an analysis that the entry no longer has.
  await plantVideo(page, title, { 'bgOverrides.0123abcd': { 1: all[6].id } });
  await resumeSong(page, title);
  await openEditor(page);
  await renderToEnd(page);
  expect((await renderedBackgrounds(page, title))[2]).toBe(all[6].filename);
});

test('changes made while a video is rendering stay on the page', async ({ page }) => {
  const title = 'E2E change while rendering';
  const { library_id: entry } = await plantVideo(page, title);
  await resumeSong(page, title);
  await openEditor(page);
  await timingInputs(page).nth(0).fill('6');
  await page.request.post('/e2e/hold-render', { form: { title } });
  const { job } = await renderVideo(page);

  await timingInputs(page).nth(0).fill('6.5');
  await timingInputs(page).nth(1).fill('11');
  const chosen = await chooseBackground(page, 1, 5);
  const asNew = page.getByLabel(t.songs.saveAsNew(title));
  await asNew.check();
  // Leaving the page and coming back does not end the render.
  await page.getByRole('link', { name: 'Songs', exact: true }).click();
  await page.goBack();
  await expect(page.getByRole('button', { name: '正在生成…' })).toBeDisabled();
  await page.request.post('/e2e/hold-render', { form: { title, on: 'false' } });
  const done = await doneJob(page, job.job_id);
  await expect(generateVideo(page)).toBeEnabled();

  // Only what was sent is stored; the rest is still on the page.
  expect(await sungStarts(page, done.analysis_id as string)).toEqual([6, 8]);
  await expect(timingInputs(page).nth(0)).toHaveValue('6.50');
  await expect(timingInputs(page).nth(1)).toHaveValue('11.00');
  await expect(asNew).toBeChecked();

  // It counts as unsaved: the library asks before it replaces the page.
  const asked: string[] = [];
  page.once('dialog', (dialog) => { asked.push(dialog.message()); void dialog.dismiss(); });
  await resumeInApp(page, title);
  await expect.poll(() => asked).toEqual([t.songs.replaceConfirm]);
  await page.goBack();
  await expect(timingInputs(page).nth(1)).toHaveValue('11.00');

  const next = await renderToEnd(page);
  expect(next.payload.timing_overrides).toEqual([
    { idx: 0, sung_start_sec: 6.5 }, { idx: 1, sung_start_sec: 11 }]);
  expect(next.done.library_id).not.toBe(entry);
  expect(await sungStarts(page, next.done.analysis_id as string)).toEqual([6.5, 11]);
  expect(await sungStarts(page, done.analysis_id as string)).toEqual([6, 8]);
  expect((await renderedBackgrounds(page, title))[2]).toBe(chosen.filename);
});

test('a list of songs from before the render ended opens the video as it is now', async ({ page }) => {
  acceptQuestions(page); // the page still holds what was sent
  const title = 'E2E waiting in the list';
  const { library_id: entry } = await plantVideo(page, title);
  await resumeSong(page, title);
  await openEditor(page);
  await timingInputs(page).nth(0).fill('6');
  await page.request.post('/e2e/hold-render', { form: { title } });
  const { job } = await renderVideo(page);
  await page.getByRole('link', { name: 'Songs', exact: true }).click();
  await expect(page.getByRole('heading', { name: title, exact: true })).toBeVisible();
  await page.request.post('/e2e/hold-render', { form: { title, on: 'false' } });
  await doneJob(page, job.job_id);

  await page.getByRole('heading', { name: title, exact: true })
    .locator('xpath=ancestor::div[.//button][1]')
    .getByRole('button', { name: t.songs.resume }).click();
  await openEditor(page);
  await expect(timingInputs(page).nth(0)).toHaveValue('6.00');
  const { done } = await renderToEnd(page);
  expect(done.library_id).toBe(entry);
  expect(await sungStarts(page, done.analysis_id as string)).toEqual([6, 8]);
});

test('two versions, a failed render and a retry in a row keep everything apart', async ({ page }) => {
  const asked = acceptQuestions(page);
  const title = 'E2E in a row';
  const again = `${title}, again`;
  const { library_id: first } = await plantVideo(page, title);
  await resumeSong(page, title);
  await openEditor(page);
  const one = await chooseBackground(page, 1, 5);
  await timingInputs(page).nth(0).fill('6');
  await renderToEnd(page);

  await page.getByLabel(t.songs.saveAsNew(title)).check();
  await page.getByLabel('中文歌名').last().fill(again);
  const two = await chooseBackground(page, 1, 7);
  await timingInputs(page).nth(0).fill('7.5');
  const second = await renderToEnd(page);
  expect(second.done.library_id).not.toBe(first);

  // The first one again: its render fails, then works.
  await resumeInApp(page, title);
  await openEditor(page);
  await expect(timingInputs(page).nth(0)).toHaveValue('6.00');
  await timingInputs(page).nth(1).fill('10');
  await page.request.post('/e2e/fail-render', { form: { title } });
  const { job } = await renderVideo(page);
  await failedJob(page, job.job_id);
  await expect(generateVideo(page)).toBeEnabled();
  await expect(timingInputs(page).nth(1)).toHaveValue('10.00');
  let row = (await libraryRows(page, title)).find((item) => item.id === first);
  expect(await sungStarts(page, row?.analysis_id as string)).toEqual([6, 8]);

  await page.request.post('/e2e/fail-render', { form: { title, on: 'false' } });
  const retried = await renderToEnd(page);
  expect(retried.done.library_id).toBe(first);
  row = (await libraryRows(page, title)).find((item) => item.id === first);
  expect(await sungStarts(page, row?.analysis_id as string)).toEqual([6, 10]);
  expect((await renderedBackgrounds(page, title))[2]).toBe(one.filename);

  await resumeInApp(page, again);
  await openEditor(page);
  await expect(timingInputs(page).nth(0)).toHaveValue('7.50');
  await expect(timingInputs(page).nth(1)).toHaveValue('8.00');
  await renderToEnd(page);
  expect((await renderedBackgrounds(page, again))[2]).toBe(two.filename);
  expect(asked).toEqual([]);
});

test('the notice about another window goes away with the next song', async ({ page }) => {
  const title = 'E2E notice';
  const other = 'E2E another song after the notice';
  const { analysis_id: analysis, library_id: entry } = await plantVideo(page, title);
  await plantVideo(page, other);
  const notice = page.getByText(t.songs.replacedNotice);
  await resumeSong(page, title);
  await openEditor(page);
  await changeElsewhere(page, title, entry, analysis);
  await renderToEnd(page);
  await expect(notice).toBeVisible();

  // Without loading the app again, which would forget the notice anyway.
  await resumeInApp(page, other);
  await openEditor(page);
  await expect(page.getByLabel(t.songs.saveAsNew(other))).toBeVisible();
  await expect(notice).toHaveCount(0);
});

test('the notice about another window does not come back after "new video"', async ({ page }) => {
  const title = 'E2E notice, then new';
  const next = 'E2E notice, the new one';
  const { analysis_id: analysis, library_id: entry } = await plantVideo(page, title);
  const { analysis_id: prepared } = await plantVideo(page, next);
  await resumeSong(page, title);
  await openEditor(page);
  await changeElsewhere(page, title, entry, analysis);
  await renderToEnd(page);
  await expect(page.getByText(t.songs.replacedNotice)).toBeVisible();
  await button(page, t.worshipVideo.newVideo).click();

  // Speech recognition is not installed here: the answer is one made before.
  await page.route('**/api/videos/analyze', (route) => route.fulfill({
    json: {
      analysis_id: prepared, slides: [], stanzas: [], occurrences: [], missing_lyrics: [], weak_slides: [] } }));
  await page.locator('input[type="file"]').first().setInputFiles(
    { name: 'new.wav', mimeType: 'audio/wav', buffer: Buffer.from('new') });
  await page.locator('input[type="text"]').first().fill(next);
  await page.locator('textarea').first().fill(videoLyrics);
  await button(page, t.worshipVideo.analyzeAudio).click();
  await expect(timingInputs(page)).toHaveCount(2);
  await renderToEnd(page);
  await expect(page.getByLabel(t.songs.saveAsNew(next))).toBeVisible();
  await expect(page.getByText(t.songs.replacedNotice)).toHaveCount(0);
});

test('generating without a preview uses the lyrics on the screen', async ({ page }) => {
  const title = 'E2E generate on screen';
  await makeSlides(page, title, 'Old first line\nSecond line\n\nThird verse line');

  // A fresh session opens the saved song: the slides come back, the preview
  // does not, so the page offers Generate.
  const browser = page.context().browser();
  if (!browser) throw new Error('no browser to open a fresh session with');
  const fresh = await browser.newContext();
  try {
    await fresh.addInitScript(() => { window.sessionStorage.setItem('app.uiLanguage', '"en"'); });
    const freshPage = await fresh.newPage();
    await resumeSong(freshPage, title);

    const generate = button(freshPage, t.lyrics.generatePpt);
    await expect(generate).toBeVisible();
    await freshPage.getByPlaceholder(t.lyrics.lyricsPlaceholder).fill('New first line\nSecond line\n\nThird verse line');

    // Generate works on the lyrics on the screen now, not the slides of the
    // last run: the request carries the edited first line.
    const req = freshPage.waitForRequest('**/api/ppt/generate');
    await generate.click();
    const payload = JSON.parse((await req).postData() ?? '') as { slides: { text: string }[] };
    expect(payload.slides.length).toBeGreaterThan(0);
    expect(payload.slides[0].text).toContain('New first line');
    expect(payload.slides.some((slide) => slide.text.includes('Old first line'))).toBe(false);
  } finally {
    await fresh.close();
  }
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

// --- The pages of the release ZIP, built without the video part --------------

test.describe('pages without the video part', () => {
  const folder = path.resolve('node_modules/.tmp/no-video');
  test.describe.configure({ mode: 'default' }); // one after the other, with one build

  test.beforeAll(() => {
    execSync(`npm run bundle -- --outDir "${folder}" --emptyOutDir`, {
      env: { ...process.env, MSP_NO_VIDEO: '1' }, stdio: 'pipe',
    });
  });

  test.beforeEach(async ({ page }) => {
    await page.route((url) => !/^\/(api|static|e2e)\//.test(url.pathname), (route) => {
      const file = path.join(folder, new URL(route.request().url()).pathname);
      return route.fulfill({ path: path.extname(file) && existsSync(file) ? file : path.join(folder, 'index.html') });
    });
  });

  const video = (page: Page, to_fix: string[]) => page.route('**/api/capabilities', (route) => route.fulfill({
    json: { features: [{ feature: 'video', ready: to_fix.length === 0, to_fix }] },
  }));

  test('the Video page lists every step in its order', async ({ page }) => {
    const node = 'Install Node.js 22.12 or newer, then open a new terminal in the project folder';
    const sync = 'uv sync --project backend --inexact --extra video';
    await video(page, [sync, node, 'npm ci --prefix remotion']);
    await page.goto('/worship-video');
    for (const [language, name] of [['en', 'EN'], ['zh', '中']] as const) {
      await button(page, name).click();
      const notice = UI_TEXT[language].featureNotice;
      await expect(page.getByText(notice.videoIntro)).toBeVisible();
      await expect(page.locator('ol > li')).toHaveText([
        notice.stop, sync, notice.steps[node], 'npm ci --prefix remotion',
        `${notice.startAndAddPreview} uv run --project backend msp serve`,
      ]);
    }
  });

  test('the Video page says so when the video part is there but the preview is not', async ({ page }) => {
    await video(page, []);
    const title = 'E2E without a player';
    const planted = await page.request.post('/e2e/plant-video', { form: { title, lyrics: videoLyrics } });
    expect(planted.ok()).toBeTruthy();
    await resumeSong(page, title);
    await openEditor(page);
    for (const [language, name] of [['en', 'EN'], ['zh', '中']] as const) {
      await button(page, name).click();
      await expect(page.getByText(UI_TEXT[language].featureNotice.noPreview)).toBeVisible();
      await expect(page.getByText(UI_TEXT[language].featureNotice.noPreviewHere)).toBeVisible();
      await expect(page.getByText(UI_TEXT[language].featureNotice.noPreviewAgain)).toBeVisible();
      await expect(page.getByText('npm.cmd ci --prefix frontend', { exact: true })).toBeVisible();
      await expect(page.getByText('npm ci --prefix frontend', { exact: true })).toBeVisible();
    }
    // The other pages work, so they say nothing.
    await page.goto('/slides');
    await expect(page.getByText(t.featureNotice.noPreview)).toHaveCount(0);
  });
});

test('pages with the video part say nothing when it is installed', async ({ page }) => {
  await page.route('**/api/capabilities', (route) => route.fulfill({
    json: { features: [{ feature: 'video', ready: true, to_fix: [] }] },
  }));
  const asked = page.waitForResponse('**/api/capabilities');
  await page.goto('/worship-video');
  await asked;
  await expect(page.locator('textarea').first()).toBeVisible();
  await expect(page.getByText(t.featureNotice.noPreview)).toHaveCount(0);
});
