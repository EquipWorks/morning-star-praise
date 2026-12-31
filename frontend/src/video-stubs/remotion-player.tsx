// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Leo Song
// Stands in for @remotion/player in the pages built without the video part
// (MSP_NO_VIDEO=1, scripts/build_release.py): the release ZIP carries no
// Remotion code, so there is no player to show. The steps that add the video
// part appear at the top of the page, as on every other page: Layout renders
// FeatureNotice for the current path. The real player returns once Node.js is
// installed and the app is started again: the pages are then rebuilt with the
// video part by themselves.

/** The parts of the real PlayerRef that the app uses. */
export type PlayerRef = {
  getCurrentFrame: () => number;
  seekTo: (frame: number) => void;
};

export function Player() {
  return null;
}