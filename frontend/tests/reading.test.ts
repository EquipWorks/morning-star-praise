// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Leo Song
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { DEFAULT_LLM_SETTINGS, resolveLLMHeaders } from '../src/hooks/useLLMSettings.ts';
import { installedModel } from '../src/utils/modelNames.ts';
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
  const text = { checkPages: 'sort {pages}.', emptyPages: 'none {pages}.', checkPicture: 'this picture' };
  assert.equal(pagesToCheckText({ plain_pages: [], empty_pages: [] }, 3, text), '');
  assert.equal(pagesToCheckText({ plain_pages: [1, 3], empty_pages: [2] }, 3, text), 'sort 1, 3. none 2.');
  assert.equal(pagesToCheckText({ plain_pages: [1], empty_pages: [] }, 1, text), 'this picture');
});

test('an installed model is found with and without ":latest"', () => {
  const installed = ['qwen3.5:latest', 'llava:13b'];
  assert.equal(installedModel(installed, 'qwen3.5'), 'qwen3.5:latest');
  assert.equal(installedModel(['qwen3.5'], 'qwen3.5:latest'), 'qwen3.5');
  assert.equal(installedModel(installed, 'llava:13b'), 'llava:13b');
  assert.equal(installedModel(installed, 'llava'), undefined); // another size
});

// Only the source is looked at here: these tests run without a browser.
test('a model name cannot be typed before its provider is chosen', () => {
  const source = readFileSync(new URL('../src/pages/TemplatesPage.tsx', import.meta.url), 'utf8');
  for (const kind of ['text', 'vision']) {
    assert.ok(source.includes(`disabledHint={draft.${kind}Provider ? '' : labels.modelNeedsProvider}`));
  }
  assert.match(source, /disabled=\{disabledHint !== ''\}/);
});
