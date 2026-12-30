// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Leo Song
import assert from 'node:assert/strict';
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
