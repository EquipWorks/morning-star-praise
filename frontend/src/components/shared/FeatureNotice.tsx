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
  if (missing.length === 0) return null;

  const t = UI_TEXT[uiLanguage].featureNotice;
  return (
    <div className="mb-6 rounded-lg border border-amber-700/50 bg-amber-900/10 px-4 py-3 text-xs text-amber-200 space-y-2">
      <p>{t.intro}</p>
      <ul className="space-y-1">
        {[...new Set(missing.flatMap((f) => f.to_fix))].map((step) => (
          <li key={step}>{t.steps[step] ?? <code className="select-all">{step}</code>}</li>
        ))}
      </ul>
    </div>
  );
}
