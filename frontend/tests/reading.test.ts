// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Leo Song
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { DEFAULT_LLM_SETTINGS, resolveLLMHeaders } from '../src/hooks/useLLMSettings.ts';
import { pagesToCheckText } from '../src/utils/pagesToCheck.ts';

test('a cloud model name is sent only together with its provider', () => {
  const named = { ...DEFAULT_LLM_SETTINGS, mode: 'api' as const, apiTextModel: 'gemini-x', apiVisionModel: 'gpt-x' };
  assert.deepEqual(resolveLLMHeaders(named), {});
  assert.deepEqual(resolveLLMHeaders({ ...named, textProvider: 'gemini', visionProvider: 'openai' }), {
    'X-LLM-Text-Provider': 'gemini', 'X-LLM-Text-Model': 'gemini-x',
    'X-LLM-Vision-Provider': 'openai', 'X-LLM-Vision-Model': 'gpt-x',
  });
});

test('pages of a score to check are named', () => {
  const text = { checkPages: 'sort {pages}.', emptyPages: 'none {pages}.' };
  assert.equal(pagesToCheckText({ plain_pages: [], empty_pages: [] }, text), '');
  assert.equal(pagesToCheckText({ plain_pages: [1, 3], empty_pages: [2] }, text), 'sort 1, 3. none 2.');
});

// Only the source is looked at here: these tests run without a browser.
for (const page of ['OcrPage', 'WorshipVideoPage']) {
  test(`${page} puts the pages to check into its message`, () => {
    const source = readFileSync(new URL(`../src/pages/${page}.tsx`, import.meta.url), 'utf8');
    assert.match(source, /setError\([^;]*pagesToCheckText\(/);
    assert.match(source, /\{error && [\s\S]{0,300}\{error\}/);
  });
}

test('a model name cannot be typed before its provider is chosen', () => {
  const source = readFileSync(new URL('../src/pages/TemplatesPage.tsx', import.meta.url), 'utf8');
  for (const kind of ['text', 'vision']) {
    assert.ok(source.includes(`disabledHint={draft.${kind}Provider ? '' : labels.modelNeedsProvider}`));
  }
  assert.match(source, /disabled=\{disabledHint !== ''\}/);
});
