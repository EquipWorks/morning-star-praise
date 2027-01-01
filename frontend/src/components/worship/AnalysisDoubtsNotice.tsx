// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Leo Song
import type { DoubtsText } from '../../utils/analysisDoubts';

export default function AnalysisDoubtsNotice({ lines, text }: { lines: string[]; text: DoubtsText }) {
  if (lines.length === 0) return null;
  return (
    <div role="status" className="rounded-lg border border-amber-700/60 bg-amber-900/20 px-4 py-3 text-sm text-amber-200">
      <p className="font-medium">{text.title}</p>
      <ul className="mt-2 list-disc space-y-1 pl-5">
        {lines.map((line, i) => <li key={i}>{line}</li>)}
      </ul>
    </div>
  );
}
