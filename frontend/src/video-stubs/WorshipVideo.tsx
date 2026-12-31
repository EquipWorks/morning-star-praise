// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Leo Song
// Stands in for the real composition (remotion/src/WorshipVideo.tsx) when the
// pages are built without the video part (MSP_NO_VIDEO=1). It is only handed
// to the stub Player, which does not render it; the file exists so the pages
// build without any Remotion code. END_SLIDE_DURATION_SEC must stay the same
// as in the real composition: the editor uses it for its frame maths.
export const END_SLIDE_DURATION_SEC = 3;

/** The real props type lives in remotion/src/WorshipVideo.tsx. */
export type WorshipVideoProps = Record<string, unknown>;

export function WorshipVideo() {
  return null;
}