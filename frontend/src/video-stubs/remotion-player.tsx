// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Leo Song
// Stands in for @remotion/player in the pages built without the video part
// (MSP_NO_VIDEO=1, scripts/build_release.py): the release ZIP carries no
// Remotion code, so there is no player to show. FeatureNotice says at the top
// of the page what to do. The real player comes with the first start after the
// video part is installed, which builds the pages again (backend/app/cli.py).
import { UI_TEXT, useUILanguage } from '../hooks/useLanguage';

/** The parts of the real PlayerRef that the app uses. */
export type PlayerRef = {
  getCurrentFrame: () => number;
  seekTo: (frame: number) => void;
};

export function Player() {
  const [uiLanguage] = useUILanguage();
  return (
    <p className="px-4 py-12 text-center text-sm text-amber-200">
      {UI_TEXT[uiLanguage].featureNotice.noPreviewHere}
    </p>
  );
}
