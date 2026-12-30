// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Leo Song
import { lazy } from 'react';
import { BrowserRouter, Navigate, Routes, Route } from 'react-router-dom';
import Layout from './components/layout/Layout';
import WordLyricsPage from './pages/WordLyricsPage';
import './index.css';

// Loaded when first opened, so the video editor and its player do not slow
// down the lyrics and slides pages.
const SlidesPage = lazy(() => import('./pages/SlidesPage'));
const YouTubePage = lazy(() => import('./pages/YouTubePage'));
const OcrPage = lazy(() => import('./pages/OcrPage'));
const SongsLibraryPage = lazy(() => import('./pages/SongsLibraryPage'));
const TemplatesPage = lazy(() => import('./pages/TemplatesPage'));
const TermsPage = lazy(() => import('./pages/TermsPage'));
const PrivacyPage = lazy(() => import('./pages/PrivacyPage'));
const AboutPage = lazy(() => import('./pages/AboutPage'));
const WorshipVideoPage = lazy(() => import('./pages/WorshipVideoPage'));

function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Layout />}>
          <Route index element={<Navigate to="/lyrics" replace />} />
          <Route path="lyrics" element={<WordLyricsPage />} />
          <Route path="slides" element={<SlidesPage />} />
          <Route path="youtube" element={<YouTubePage />} />
          <Route path="ocr" element={<OcrPage />} />
          <Route path="worship-video" element={<WorshipVideoPage />} />
          <Route path="songs" element={<SongsLibraryPage />} />
          <Route path="templates" element={<TemplatesPage />} />
          <Route path="about" element={<AboutPage />} />
          <Route path="terms" element={<TermsPage />} />
          <Route path="privacy" element={<PrivacyPage />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}

export default App;
