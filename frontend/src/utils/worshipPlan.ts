// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Leo Song
import type {
  AnalysisDoubts, AnalyzedSlide, AnalyzedStanzaOccurrence, WorshipPlanResponse,
} from '../api/client';

/** What "Analyze" showed, from the plan it left on the server. Matches the
 *  answer of `_analyze_sync` in backend/app/routers/videos.py. */
export function analyzedFromPlan(
  plan: WorshipPlanResponse['plan'],
): { slides: AnalyzedSlide[]; occurrences: AnalyzedStanzaOccurrence[]; doubts: AnalysisDoubts } {
  return {
    doubts: { missing_lyrics: plan.missing_lyrics, weak_slides: plan.weak_slides },
    occurrences: plan.occurrences,
    slides: plan.timed.map((slide, i) => ({
      text: slide.text,
      start_sec: slide.start,
      end_sec: slide.end,
      sung_start_sec: slide.sung_start ?? slide.start,
      sung_end_sec: slide.sung_end ?? slide.end,
      lead_sec: slide.lead,
      stanza_idx: plan.chunk_stanza_idx[i] ?? -1,
      background_group_idx: plan.chunk_background_group[i] ?? Math.floor(i / 2),
    })),
  };
}
