// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Leo Song
import type { PagesToCheck } from '../api/client';

/** Which of the `count` pages of a score to compare with the result, or '' when none. */
export function pagesToCheckText(
  found: PagesToCheck, count: number,
  text: { checkPages: string; emptyPages: string; checkPicture: string },
): string {
  if (count === 1) return found.plain_pages.length > 0 ? text.checkPicture : '';
  return ([[text.checkPages, found.plain_pages], [text.emptyPages, found.empty_pages]] as const)
    .filter(([, pages]) => pages.length > 0)
    .map(([message, pages]) => message.replace('{pages}', pages.join(', ')))
    .join(' ');
}
