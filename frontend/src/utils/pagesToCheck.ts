// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Leo Song
import type { PagesToCheck } from '../api/client';

/** Which pages of a score to compare with the result, or '' when none. */
export function pagesToCheckText(
  found: PagesToCheck, text: { checkPages: string; emptyPages: string },
): string {
  return ([[text.checkPages, found.plain_pages], [text.emptyPages, found.empty_pages]] as const)
    .filter(([, pages]) => pages.length > 0)
    .map(([message, pages]) => message.replace('{pages}', pages.join(', ')))
    .join(' ');
}
