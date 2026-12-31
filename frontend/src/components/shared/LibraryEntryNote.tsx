// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Leo Song
import { useMemo, useSyncExternalStore } from 'react';
import { useUILanguage, UI_TEXT } from '../../hooks/useLanguage';
import {
  entryReplaced, isSameSong, onEntryReplaced, onLibraryEntryChange, readLibraryEntry,
  writeLibraryEntry, type SongText, type SourcePage,
} from '../../utils/pageSnapshot';

/** Making a saved song again updates its entry in the Songs Library. This lets
 *  a person keep that entry and add another one. Shows nothing for a new song.
 *  When another window changed the entry meanwhile, the save became a second
 *  entry instead — the notice says so, so no version is lost silently. */
export default function LibraryEntryNote({ page, song }: { page: SourcePage; song: SongText }) {
  const [uiLanguage] = useUILanguage();
  const stored = useSyncExternalStore(onLibraryEntryChange, () => JSON.stringify(readLibraryEntry(page)));
  const entry = useMemo(() => JSON.parse(stored) as ReturnType<typeof readLibraryEntry>, [stored]);
  const replaced = useSyncExternalStore(onEntryReplaced, () => entryReplaced(page));
  if (!entry || !isSameSong(entry, song)) return null;
  return (
    <div className="space-y-1">
      <label className="flex items-center gap-2 cursor-pointer text-xs text-slate-400">
        <input
          type="checkbox"
          checked={entry.asNew ?? false}
          onChange={(e) => writeLibraryEntry(page, { ...entry, asNew: e.target.checked })}
          className="rounded border-slate-600 bg-slate-800 text-gold-600 focus:ring-gold-500"
        />
        {UI_TEXT[uiLanguage].songs.saveAsNew(entry.title)}
      </label>
      {replaced && (
        <p className="text-xs text-amber-400" role="status">
          {UI_TEXT[uiLanguage].songs.replacedNotice}
        </p>
      )}
    </div>
  );
}
