// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Leo Song
import { PREFIX, type SourcePage } from '../utils/pageSnapshot';
import { usePersistedState } from './usePersistedState';
import { useTemplateDefaults, type PaddingStyle } from './useTemplateDefaults';

/** The backdrop for one page: that of the reopened song, else the one from
 *  Settings. The function goes back to the one from Settings. */
export function usePagePadding(page: SourcePage): [PaddingStyle, () => void] {
  const template = useTemplateDefaults();
  const [own, setOwn] = usePersistedState<PaddingStyle | null>(`${PREFIX[page]}paddingStyle`, null);
  return [own ?? template.paddingStyle, () => setOwn(null)];
}
