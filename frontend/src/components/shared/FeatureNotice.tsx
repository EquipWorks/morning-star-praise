// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Leo Song
import { useEffect, useState } from 'react';
import { getCapabilities, type FeatureStatus } from '../../api/client';
import { UI_TEXT, useUILanguage } from '../../hooks/useLanguage';

const PAGE_FEATURES: Record<string, FeatureStatus['feature'][]> = {
  '/youtube': ['youtube', 'youtube-frames'],
  '/ocr': ['llm-images', 'sheet'],
  '/worship-video': ['video'],
  '/songs': ['library'],
};

const BOX = 'mb-6 rounded-lg border border-amber-700/50 bg-amber-900/10 px-4 py-3 text-xs text-amber-200 space-y-2';

/** Says up front which optional parts this page still needs, instead of
 *  letting the user fill in a form and fail at the last step. */
export default function FeatureNotice({ path }: { path: string }) {
  const [uiLanguage] = useUILanguage();
  const [features, setFeatures] = useState<FeatureStatus[]>([]);
  useEffect(() => {
    getCapabilities().then(setFeatures).catch(() => {});
  }, [path]);

  const needed = PAGE_FEATURES[path] ?? [];
  const missing = features.filter((f) => needed.includes(f.feature) && !f.ready);
  const t = UI_TEXT[uiLanguage].featureNotice;
  const isVideo = path === '/worship-video';
  if (missing.length === 0) {
    if (!isVideo || __VIDEO_PREVIEW__ || features.length === 0) return null;
    return (
      <div className={BOX}>
        <p>{t.noPreview}</p>
        <p>{t.noPreviewAgain}</p>
        <ul className="space-y-1">
          <li>Windows: <code className="select-all">npm.cmd ci --prefix frontend</code></li>
          <li>Mac / Linux: <code className="select-all">npm ci --prefix frontend</code></li>
        </ul>
      </div>
    );
  }

  const steps = [...new Set(missing.flatMap((f) => f.to_fix))].map((step) => (
    <li key={step}>{t.steps[step] ?? <code className="select-all">{step}</code>}</li>
  ));
  if (isVideo) {
    return (
      <div className={BOX}>
        <p>{t.videoIntro}</p>
        <ol className="list-decimal space-y-1 pl-5">
          <li>{t.stop}</li>
          {steps}
          <li>
            {__VIDEO_PREVIEW__ ? t.start : t.startAndAddPreview}{' '}
            <code className="select-all">uv run --project backend msp serve</code>
          </li>
        </ol>
      </div>
    );
  }
  return (
    <div className={BOX}>
      <p>{t.intro}</p>
      <ul className="space-y-1">{steps}</ul>
    </div>
  );
}
