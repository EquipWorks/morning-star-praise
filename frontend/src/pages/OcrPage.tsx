// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Leo Song
import { useState, useRef } from 'react';
import BackgroundPicker from '../components/ppt/BackgroundPicker';
import FontSettings from '../components/ppt/FontSettings';
import SlideDeck from '../components/ppt/SlideDeck';
import UsageBadge from '../components/shared/UsageBadge';
import ClearCurrentButton from '../components/shared/ClearCurrentButton';
import LibraryEntryNote from '../components/shared/LibraryEntryNote';
import { usePagePadding } from '../hooks/usePagePadding';
import { usePersistedState } from '../hooks/usePersistedState';
import { usePersistedFile } from '../hooks/usePersistedFile';
import { useUILanguage, UI_TEXT } from '../hooks/useLanguage';
import { useActiveLLM } from '../hooks/useActiveLLM';
import { useTemplateDefaults } from '../hooks/useTemplateDefaults';
import { useUsageTracker } from '../hooks/useUsageTracker';
import {
  parseLyrics,
  generatePPT,
  getDownloadUrl,
  uploadSheet,
  analyzeSheet,
  deleteSheet,
  extractLyricsFromScore,
  getApiErrorDetail,
  type SheetCrop,
  type SheetMode,
} from '../api/client';
import type { SlideData } from '../types';
import { markUnsaved, writeLibraryEntry } from '../utils/pageSnapshot';
import { pagesToCheckText } from '../utils/pagesToCheck';
import {
  scoreFromText, slidesFromVerses, withoutLabels, type ScoreText, type ScoreVerse,
} from '../utils/scoreSlides';

const SHEET_MODE_OPTIONS: { value: SheetMode; label: string; hint: string }[] = [
  { value: 'rebuild',   label: '扒谱',      hint: 'homr → Verovio 干净排版，本地横线检测裁切（耗时最长）' },
  { value: 'crop',      label: '截图',      hint: '用本地横线检测定位，保留原图谱线和歌词' },
  { value: 'crop_llm',  label: '截图 (AI)', hint: '用当前选择的 vision LLM 定位，通常对复杂排版更准' },
];

export default function OcrPage() {
  const [uiLanguage] = useUILanguage();
  const t = UI_TEXT[uiLanguage].ocr;
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = usePersistedFile('ocr.sourceFile');
  const [dragOver, setDragOver] = useState(false);
  const [extracting, setExtracting] = useState(false);
  const [error, setError] = useState('');

  // Persisted inputs
  const [title, setTitle] = usePersistedState('ocr.title', '');
  const [composer, setComposer] = usePersistedState('ocr.composer', '');
  // ``rawLyrics`` is the full OCR output (kept untouched so the user can
  // switch filter modes without re-running OCR). ``lyrics`` is the filtered
  // view shown in the textarea and used for PPT generation.
  const [rawLyrics, setRawLyrics] = usePersistedState('ocr.rawLyrics', '');
  const [lyrics, setLyrics] = usePersistedState('ocr.lyrics', '');
  const [language, setLanguage] = usePersistedState<'en' | 'zh-hans' | 'zh-hant'>(
    'ocr.language',
    'en',
  );
  // Of the whole score, for when a filter brings the Chinese lines back.
  const [scoreLanguage, setScoreLanguage] = usePersistedState('ocr.scoreLanguage', language);
  type LangFilter = 'both' | 'zh' | 'en';
  const [langFilter, setLangFilter] = usePersistedState<LangFilter>('ocr.langFilter', 'both');
  const template = useTemplateDefaults();
  const activeLLM = useActiveLLM();
  const [maxLines, setMaxLines] = usePersistedState('ocr.maxLines', template.maxLinesPerSlide);
  const [maxWidth, setMaxWidth] = usePersistedState('ocr.maxWidth', template.maxWidthPerRow);
  const [primaryFontSize, setPrimaryFontSize] = usePersistedState<number | null>(
    'ocr.primaryFontSize',
    template.primaryFontSize,
  );
  const [secondaryFontSize, setSecondaryFontSize] = usePersistedState<number | null>(
    'ocr.secondaryFontSize',
    null,
  );
  const [lineSpacing, setLineSpacing] = usePersistedState<number | null>(
    'ocr.lineSpacing',
    template.lineSpacing,
  );
  const [selectedBgIds, setSelectedBgIds] = usePersistedState<number[]>('ocr.selectedBgIds', []);
  const [paddingStyle, resetPadding] = usePagePadding('ocr');

  const [pages, setPages] = usePersistedState('ocr.pages', 0);
  const [structuredVerses, setStructuredVerses] = usePersistedState<ScoreVerse[] | null>(
    'ocr.structuredVerses',
    null,
  );
  // The text of each page, when the score was not sorted into verses.
  const [pageTexts, setPageTexts] = usePersistedState<string[]>('ocr.pageTexts', []);
  const [slides, setSlides] = usePersistedState<SlideData[]>('ocr.slides', []);
  const [preview, setPreview] = usePersistedState<{ text: string; background_url: string }[]>(
    'ocr.preview',
    [],
  );
  const [filename, setFilename] = usePersistedState('ocr.filename', '');
  const [generating, setGenerating] = useState(false);
  const { usage, refreshUsage } = useUsageTracker();

  // Sheet music pipeline — reuses the OCR file; upload runs in parallel with
  // OCR, analyze fires once we know the final chunk count.
  const [sheetSession, setSheetSession] = usePersistedState<string | null>('ocr.sheetSession', null);
  // One for each slide, null where the page of the slide has no music.
  const [sheetCrops, setSheetCrops] = usePersistedState<(SheetCrop | null)[]>('ocr.sheetCrops', []);
  // Every row of music once, with its page.
  const [rows, setRows] = usePersistedState<{ mode: SheetMode; crops: SheetCrop[] } | null>('ocr.rows', null);
  const [sheetAnalyzing, setSheetAnalyzing] = useState(false);
  const [sheetMode, setSheetMode] = usePersistedState<SheetMode>('ocr.sheetMode', 'rebuild');

  // Keep lines whose language matches the filter.
  //   both → keep everything
  //   zh   → keep lines containing at least one CJK char
  //   en   → keep lines with no CJK char and at least one Latin letter/digit
  // Blank lines are preserved in both/zh/en so verse/chorus section breaks survive.
  const applyLangFilter = (text: string, mode: LangFilter): string => {
    if (mode === 'both') return text;
    const hasCJK = (s: string) => /[\u4e00-\u9fff]/.test(s);
    const hasLatin = (s: string) => /[A-Za-z0-9]/.test(s);
    const kept: string[] = [];
    for (const line of text.split('\n')) {
      if (line.trim() === '') { kept.push(line); continue; }
      const keep = mode === 'zh' ? hasCJK(line) : (hasLatin(line) && !hasCJK(line));
      if (keep) kept.push(line);
    }
    // Collapse runs of blank lines left behind by dropped lines so the
    // verse-break spacing still reads naturally.
    const out: string[] = [];
    let prevBlank = false;
    for (const line of kept) {
      const blank = line.trim() === '';
      if (blank && prevBlank) continue;
      out.push(line);
      prevBlank = blank;
    }
    while (out.length && out[0].trim() === '') out.shift();
    while (out.length && out[out.length - 1].trim() === '') out.pop();
    return out.join('\n');
  };

  // Monotonic request id — each layOut call bumps this, and only commits its
  // result when its id matches. Prevents a slow earlier call from clobbering
  // a faster later one (e.g. rebuild landing after the user already switched
  // to crop mode).
  const layOutIdRef = useRef(0);

  const handleClearCurrentContent = () => {
    if (sheetSession) void deleteSheet(sheetSession).catch(() => {});
    setFile(null);
    setTitle('');
    setComposer('');
    setRawLyrics('');
    setLyrics('');
    setPages(0);
    setStructuredVerses(null);
    setPageTexts([]);
    setSlides([]);
    setPreview([]);
    setFilename('');
    setSelectedBgIds([]);
    setSheetSession(null);
    setSheetCrops([]);
    setRows(null);
    resetPadding();
    writeLibraryEntry('ocr', null);
    setError('');
    if (fileInputRef.current) fileInputRef.current.value = '';
  };

  /** Make the slides, each with the music from the page its words came from. */
  const layOut = async (
    text: ScoreText, lang: string, session = sheetSession, mode = sheetMode, known = rows,
  ) => {
    const id = ++layOutIdRef.current;
    const commit = (next: SlideData[], crops: (SheetCrop | null)[]) => {
      if (layOutIdRef.current !== id) return;
      setSlides(next);
      setSheetCrops(crops);
      // The last result does not show these slides. Without it, the page offers to make them.
      setPreview([]);
      setFilename('');
    };
    setSheetAnalyzing(session !== null);
    try {
      if (text.verses) {
        let crops: SheetCrop[] = [];
        if (session) {
          crops = known?.mode === mode
            ? known.crops
            : await analyzeSheet(session, 'rows', mode)
                .then((found) => found.crops.filter((crop) => crop !== null)).catch(() => []);
          if (layOutIdRef.current === id && crops.length > 0) setRows({ mode, crops });
        }
        const made = slidesFromVerses(text.verses, crops);
        commit(made.map((slide) => ({ text: slide.text })), crops.length ? made.map((slide) => slide.row) : []);
        return;
      }
      const parsed = await Promise.all(text.pageTexts.map(async ({ text: page }) =>
        (page.trim() ? (await parseLyrics(page, lang, maxLines, 0, maxWidth)).slides : [])));
      const slidePages = parsed.flatMap((page, i) => page.map(() => text.pageTexts[i].page));
      commit(parsed.flat(), []);
      if (session && slidePages.length > 0) {
        const known = slidePages.filter((page) => page !== undefined);
        const wanted = known.length === slidePages.length ? { slidePages: known } : { count: slidePages.length };
        const found = await analyzeSheet(session, wanted, mode).catch(() => null);
        commit(parsed.flat(), found?.crops.some(Boolean) ? found.crops : []);
      }
    } finally {
      if (layOutIdRef.current === id) setSheetAnalyzing(false);
    }
  };

  /** What was read from the score, in the chosen language. */
  const readScore = (
    filter: LangFilter, verses = structuredVerses, texts = pageTexts, whole = rawLyrics,
  ): ScoreText => ({
    verses: verses && filterVerses(verses, filter),
    // A single picture, and work saved by an earlier version, have the whole text only.
    pageTexts: texts.length
      ? texts.map((text, i) => ({ text: applyLangFilter(text, filter), page: i + 1 }))
      : [{ text: applyLangFilter(whole, filter) }],
  });

  /** The words in the text box, with the pages they came from. */
  const currentScore = (): ScoreText => {
    const read = readScore(langFilter);
    return lyrics === applyLangFilter(rawLyrics, langFilter) ? read : scoreFromText(lyrics, read);
  };

  const handleFile = (f: File) => {
    const allowed = ['image/jpeg', 'image/png', 'image/webp', 'application/pdf'];
    if (!allowed.includes(f.type)) {
      setError('Unsupported file type. Use JPG, PNG, WebP, or PDF.');
      return;
    }
    if (f.size > 10 * 1024 * 1024) {
      setError('File too large. Max 10MB.');
      return;
    }
    setFile(f);
    markUnsaved('ocr');
    setError('');
  };

  const handleExtract = async () => {
    if (!file) return;
    setExtracting(true);
    setError('');
    setPreview([]);
    setFilename('');

    // Clear any prior sheet session — each extract is a fresh upload.
    if (sheetSession) {
      await deleteSheet(sheetSession).catch(() => {});
      setSheetSession(null);
    }
    setSlides([]);
    setSheetCrops([]);
    setRows(null);
    resetPadding();
    writeLibraryEntry('ocr', null); // the next result is another song

    try {
      // OCR extract + sheet upload run in parallel: OCR pulls lyrics while
      // the sheet upload primes the OMR pipeline for the same file.
      const [data, sheetUploadResult] = await Promise.all([
        extractLyricsFromScore(file),
        uploadSheet(file).catch(() => null),
      ]);
      setRawLyrics(data.lyrics);
      const filtered = applyLangFilter(data.lyrics, langFilter);
      setLyrics(filtered);
      setLanguage(data.language as typeof language);
      setScoreLanguage(data.language as typeof language);
      setPages(data.pages);
      setError(data.lyrics.trim() ? pagesToCheckText(data, data.pages, t) : t.noLyrics);

      const allVerses = data.structured?.verses ?? null;
      setStructuredVerses(allVerses);
      setPageTexts(data.page_lyrics);
      const session = sheetUploadResult?.session_id ?? null;
      setSheetSession(session);
      await layOut(
        readScore(langFilter, allVerses, data.page_lyrics, data.lyrics),
        data.language, session, sheetMode, null);
    } catch (err: unknown) {
      setError(getApiErrorDetail(err) || 'OCR extraction failed');
    } finally {
      setExtracting(false);
      refreshUsage();
    }
  };

  // Filter a structured verses list against the language mode. An entry can
  // hold a Chinese line and its English line, separated by a line break: keep
  // the matching half. Empty entries and verses are dropped.
  const filterVerses = (
    verses: ScoreVerse[], mode: LangFilter,
  ): ScoreVerse[] => {
    if (mode === 'both') return verses;
    return verses
      .map((v) => ({
        ...v,
        lines: v.lines.map((entry) => applyLangFilter(entry, mode)).filter(Boolean),
      }))
      .filter((v) => v.lines.length > 0);
  };

  const handleLangFilterChange = async (next: LangFilter) => {
    setLangFilter(next);
    if (!rawLyrics.trim()) return;
    const filtered = applyLangFilter(rawLyrics, next);
    setLyrics(filtered);
    const nextLang = !/[\u4e00-\u9fff]/.test(filtered) ? 'en'
      : scoreLanguage === 'zh-hant' ? 'zh-hant' : 'zh-hans';
    setLanguage(nextLang);
    await layOut(readScore(next), nextLang).catch(() => setError('Failed to parse lyrics'));
  };

  const handleSheetModeChange = async (next: SheetMode) => {
    if (next === sheetMode) return;
    setSheetMode(next);
    // Cut the music again in the new mode, so the preview immediately
    // reflects the user's choice.
    if (sheetSession && slides.length > 0) {
      await layOut(currentScore(), language, sheetSession, next).catch(() => setError('Failed to parse lyrics'));
    }
  };

  const handleReparse = async () => {
    if (!lyrics.trim()) return;
    // Split by the music only when rows of staff were really found. Without
    // them the page joins the text by the line limit chosen below, like the
    // lyrics page does — it must not cut one line per slide.
    await layOut(rows ? currentScore() : { verses: null, pageTexts: [{ text: withoutLabels(lyrics) }] }, language)
      .catch(() => setError('Failed to parse lyrics'));
  };

  const handleGenerate = async () => {
    if (!title.trim() || slides.length === 0) return;
    setGenerating(true);
    setError('');
    try {
      const result = await generatePPT(
        title, slides, language,
        selectedBgIds.length > 0 ? selectedBgIds : undefined, composer, false,
        primaryFontSize ?? undefined,
        secondaryFontSize ?? undefined,
        lineSpacing ?? undefined,
        paddingStyle,
        sheetSession && sheetCrops.length > 0
          ? {
              sessionId: sheetSession,
              // '' for a slide without music
              cropNames: sheetCrops.map((c) => c?.filename ?? ''),
            }
          : undefined,
        undefined,
        {
          page: 'ocr',
          fields: {
            composer, rawLyrics, lyrics, scoreLanguage, langFilter, maxLines, maxWidth, selectedBgIds,
            pages, structuredVerses, pageTexts, slides, sheetSession, sheetCrops, rows, sheetMode,
          },
        },
      );
      setPreview(result.slides_preview);
      setFilename(result.filename);
    } catch { setError('Failed to generate PPT'); }
    finally { setGenerating(false); }
  };

  return (
    <div className="space-y-6">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h2 className="text-lg font-semibold text-white">{t.title}</h2>
          <p className="text-sm text-slate-400">{t.subtitle}</p>
        </div>
        <ClearCurrentButton
          onClick={handleClearCurrentContent}
          disabled={extracting || generating || sheetAnalyzing}
        />
      </div>

      {/* Upload Zone */}
      {!lyrics && (
        <div
          onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
          onDragLeave={() => setDragOver(false)}
          onDrop={(e) => { e.preventDefault(); setDragOver(false); if (e.dataTransfer.files[0]) handleFile(e.dataTransfer.files[0]); }}
          onClick={() => fileInputRef.current?.click()}
          className={`border-2 border-dashed rounded-xl p-12 text-center cursor-pointer transition-colors ${
            dragOver ? 'border-gold-500 bg-gold-500/10' : 'border-slate-600 hover:border-slate-500'
          }`}
        >
          <input
            ref={fileInputRef}
            type="file"
            accept=".jpg,.jpeg,.png,.webp,.pdf"
            className="hidden"
            onChange={(e) => { if (e.target.files?.[0]) handleFile(e.target.files[0]); }}
          />
          <svg className="w-12 h-12 mx-auto mb-4 text-slate-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M7 16a4 4 0 01-.88-7.903A5 5 0 1115.9 6L16 6a5 5 0 011 9.9M15 13l-3-3m0 0l-3 3m3-3v12" />
          </svg>
          {file ? (
            <p className="text-white font-medium">{file.name} ({(file.size / 1024 / 1024).toFixed(1)}MB)</p>
          ) : (
            <p className="text-slate-400">Drop sheet music here or click to browse<br />
              <span className="text-xs">JPG, PNG, WebP, PDF (max 10MB)</span>
            </p>
          )}
        </div>
      )}

      {file && !lyrics && (
        <div className="space-y-3">
          <div className="flex items-center gap-3 flex-wrap">
            <span className="text-sm text-slate-300">乐谱模式:</span>
            <div className="flex rounded-lg overflow-hidden border border-slate-600">
              {SHEET_MODE_OPTIONS.map((opt) => (
                <button
                  key={opt.value}
                  onClick={() => setSheetMode(opt.value)}
                  title={opt.hint}
                  className={`px-3 py-1.5 text-sm font-medium transition-colors ${
                    sheetMode === opt.value
                      ? 'bg-gold-600 text-white'
                      : 'bg-slate-800 text-slate-400 hover:bg-slate-700'
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>
            <span className="text-xs text-slate-500">
              {SHEET_MODE_OPTIONS.find((o) => o.value === sheetMode)?.hint}
            </span>
          </div>
          <ActiveLLMBadge activeLLM={activeLLM} sheetMode={sheetMode} />
          <button
            onClick={handleExtract}
            disabled={extracting}
            className="w-full bg-gold-600 hover:bg-gold-700 disabled:opacity-50 text-white py-3 rounded-lg font-medium text-lg transition-colors"
          >
            {extracting ? 'Extracting lyrics with AI...' : 'Extract Lyrics'}
          </button>
        </div>
      )}

      {error && (
        <div className="bg-red-900/30 border border-red-700 rounded-lg px-4 py-3 text-red-300 text-sm">{error}</div>
      )}

      {/* Extracted Lyrics Editor */}
      {lyrics && (
        <div className="space-y-6">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-3">
              <input
                type="text"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="Song title..."
                className="bg-slate-800 border border-slate-600 rounded-lg px-4 py-2 text-white focus:outline-none focus:ring-2 focus:ring-gold-500 w-56"
              />
              <input
                type="text"
                value={composer}
                onChange={(e) => setComposer(e.target.value)}
                placeholder="Composer..."
                className="bg-slate-800 border border-slate-600 rounded-lg px-4 py-2 text-white text-sm focus:outline-none focus:ring-2 focus:ring-gold-500 w-44"
              />
              <span className="text-xs text-slate-500">{pages} page(s)</span>
            </div>
            <div className="flex items-center gap-2">
              <div className="flex rounded-lg overflow-hidden border border-slate-600">
                {[
                  { value: 'both', label: '保持中英文' },
                  { value: 'zh', label: '中文 Only' },
                  { value: 'en', label: '英文 Only' },
                ].map((opt) => (
                  <button
                    key={opt.value}
                    onClick={() => handleLangFilterChange(opt.value as LangFilter)}
                    className={`px-3 py-1.5 text-sm font-medium transition-colors ${
                      langFilter === opt.value
                        ? 'bg-gold-600 text-white'
                        : 'bg-slate-800 text-slate-400 hover:bg-slate-700'
                    }`}
                  >
                    {opt.label}
                  </button>
                ))}
              </div>
            </div>
          </div>

          <textarea
            value={lyrics}
            onChange={(e) => setLyrics(e.target.value)}
            rows={10}
            className="w-full bg-slate-800 border border-slate-600 rounded-lg px-4 py-3 text-white font-mono text-sm leading-relaxed resize-y focus:outline-none focus:ring-2 focus:ring-gold-500"
          />

          <div className="flex items-center gap-4 flex-wrap">
            <div className="flex items-center gap-2">
              <label className="text-xs text-slate-400">Max lines/slide:</label>
              {sheetSession ? (
                <span className="bg-slate-800 border border-slate-700 rounded px-2 py-1 text-sm text-slate-500">
                  自动
                </span>
              ) : (
                <select value={maxLines} onChange={(e) => setMaxLines(Number(e.target.value))} className="bg-slate-800 border border-slate-600 rounded px-2 py-1 text-sm text-white">
                  {[4,5,6,7,8].map(n => <option key={n} value={n}>{n}</option>)}
                </select>
              )}
            </div>
            <div className="flex items-center gap-2">
              <label className="text-xs text-slate-400">Max chars/row:</label>
              {sheetSession ? (
                <span className="bg-slate-800 border border-slate-700 rounded px-2 py-1 text-sm text-slate-500">
                  自动
                </span>
              ) : (
                <select value={maxWidth} onChange={(e) => setMaxWidth(Number(e.target.value))} className="bg-slate-800 border border-slate-600 rounded px-2 py-1 text-sm text-white">
                  {[8,10,12,14,16,20].map(n => <option key={n} value={n}>{n}</option>)}
                </select>
              )}
            </div>
            <FontSettings
              primaryFontSize={primaryFontSize}
              setPrimaryFontSize={setPrimaryFontSize}
              secondaryFontSize={secondaryFontSize}
              setSecondaryFontSize={setSecondaryFontSize}
              lineSpacing={lineSpacing}
              setLineSpacing={setLineSpacing}
              showSecondary={false}
            />
            <button onClick={handleReparse} className="bg-slate-700 hover:bg-slate-600 text-white px-4 py-1.5 rounded-lg text-sm font-medium transition-colors">
              Re-parse ({slides.length} slides)
            </button>
            <button onClick={() => { setLyrics(''); setFile(null); setSlides([]); setPreview([]); }} className="text-xs text-slate-500 hover:text-slate-300">
              Upload new file
            </button>
          </div>

          {slides.length > 0 && sheetSession && (
            <div className="flex items-center gap-3">
              <span className="text-xs text-slate-400">乐谱模式:</span>
              <div className="flex rounded-lg overflow-hidden border border-slate-600">
                {SHEET_MODE_OPTIONS.map((opt) => (
                  <button
                    key={opt.value}
                    onClick={() => handleSheetModeChange(opt.value)}
                    title={opt.hint}
                    className={`px-3 py-1.5 text-sm font-medium transition-colors ${
                      sheetMode === opt.value
                        ? 'bg-gold-600 text-white'
                        : 'bg-slate-800 text-slate-400 hover:bg-slate-700'
                    }`}
                  >
                    {opt.label}
                  </button>
                ))}
              </div>
            </div>
          )}

          {slides.length > 0 && (
            <SheetStatusBanner
              analyzing={sheetAnalyzing}
              cropCount={sheetCrops.filter(Boolean).length}
              hasSession={!!sheetSession}
            />
          )}

          {sheetCrops.length > 0 && !preview.length && (
            <div className="bg-slate-800/50 rounded-lg p-4 border border-slate-700">
              <h3 className="text-sm font-medium text-slate-300 mb-3">乐谱片段预览</h3>
              <div className="grid grid-cols-2 md:grid-cols-3 gap-3">
                {slides.map((slide, idx) => {
                  const crop = sheetCrops[idx];
                  return (
                    <div key={idx} className="rounded-lg border border-slate-700 bg-slate-900/60 overflow-hidden">
                      {crop ? (
                        <img
                          src={crop.url}
                          alt={`Slide ${idx + 1} sheet`}
                          className="w-full h-24 object-contain bg-white"
                        />
                      ) : (
                        <div className="w-full h-24 grid place-items-center text-xs text-slate-500 bg-slate-900">
                          无乐谱
                        </div>
                      )}
                      <div className="px-2 py-1 text-[11px] text-slate-300 truncate">
                        {idx + 1}. {slide.text || <span className="italic text-slate-500">(空白)</span>}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {slides.length > 0 && preview.length === 0 && (
            <>
              <div className="bg-slate-800/50 rounded-lg p-4 border border-slate-700">
                <h3 className="text-sm font-medium text-slate-300 mb-3">{t.backgrounds}</h3>
                <BackgroundPicker selectedIds={selectedBgIds} onSelect={setSelectedBgIds} />
              </div>
              <LibraryEntryNote page="ocr" song={{ title, lyrics }} />
              <button onClick={handleGenerate} disabled={generating || !title.trim() || sheetAnalyzing}
                className="w-full bg-gold-600 hover:bg-gold-700 disabled:opacity-50 text-white py-3 rounded-lg font-medium text-lg transition-colors">
                {generating
                  ? 'Generating...'
                  : sheetAnalyzing
                    ? 'Waiting for sheet analysis...'
                    : 'Generate PPT'}
              </button>
            </>
          )}
        </div>
      )}

      {preview.length > 0 && (
        <>
          <SlideDeck
            title={title}
            slides={preview}
            filename={filename}
            primaryFontSize={primaryFontSize ?? undefined}
            secondaryFontSize={secondaryFontSize ?? undefined}
            lineSpacingMultiplier={lineSpacing ?? undefined}
            language={language}
            onDownload={async () => {
            if (!filename) return;
            await refreshUsage();
            const a = document.createElement('a');
            a.href = getDownloadUrl(filename);
            a.download = filename;
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
          }} onSlidesChange={setPreview} />
          <UsageBadge usage={usage} />
        </>
      )}
    </div>
  );
}

function LLMStatusPill({
  label,
  model,
  configured,
}: {
  label: string;
  model: string;
  configured: boolean;
}) {
  const [uiLanguage] = useUILanguage();
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded px-2 py-0.5 border ${
        configured ? 'border-slate-600 bg-slate-800/50 text-slate-300'
                    : 'border-amber-700/60 bg-amber-900/20 text-amber-300'
      }`}
    >
      <span className="font-medium">{label || '—'}</span>
      <span className="text-slate-500">{model || (configured && UI_TEXT[uiLanguage].templates.modelNotInstalled)}</span>
      {!configured && <span title="API key missing">⚠</span>}
    </span>
  );
}

function ActiveLLMBadge({
  activeLLM, sheetMode,
}: {
  activeLLM: ReturnType<typeof useActiveLLM>;
  sheetMode: SheetMode;
}) {
  // The OCR path always calls the vision provider; the AI-detection mode
  // also hits the vision provider. For clarity show both text (used by the
  // OCR JSON prompt) and vision (used for the image itself) when they
  // differ — collapse to one line when they're the same.
  const { textProvider, textModel, textLabel, textConfigured,
          visionProvider, visionModel, visionLabel, visionConfigured } = activeLLM;
  const aiDetection = sheetMode === 'crop_llm';
  const same = textProvider === visionProvider && textModel === visionModel;

  return (
    <div className="flex items-center gap-2 text-xs text-slate-400 flex-wrap">
      <span>当前调用模型:</span>
      {same ? (
        <>
          <span>OCR/视觉</span>
          <LLMStatusPill label={visionLabel} model={visionModel} configured={visionConfigured} />
        </>
      ) : (
        <>
          <span>OCR</span>
          <LLMStatusPill label={visionLabel} model={visionModel} configured={visionConfigured} />
          <span className="text-slate-600">·</span>
          <span>文本</span>
          <LLMStatusPill label={textLabel} model={textModel} configured={textConfigured} />
        </>
      )}
      {aiDetection && (
        <span className="text-slate-500">（AI 定位也使用视觉 provider）</span>
      )}
    </div>
  );
}

function SheetStatusBanner({
  analyzing, cropCount, hasSession,
}: {
  analyzing: boolean;
  cropCount: number;
  hasSession: boolean;
}) {
  if (!hasSession) return null;
  if (analyzing) {
    return (
      <div className="rounded-lg border border-sky-700/60 bg-sky-900/20 px-4 py-2 text-xs text-sky-200">
        正在从原图切分乐谱片段…（首次识别会下载 OMR 模型，约 2-3 分钟）
      </div>
    );
  }
  if (cropCount > 0) {
    return (
      <div className="rounded-lg border border-emerald-700/60 bg-emerald-900/20 px-4 py-2 text-xs text-emerald-200">
        ✓ 已识别 {cropCount} 段乐谱，PPT 生成时每张 slide 会显示对应片段
      </div>
    );
  }
  return (
    <div className="rounded-lg border border-amber-700/60 bg-amber-900/20 px-4 py-2 text-xs text-amber-200">
      未识别到五线谱（可能是手抄谱或多栏排版），PPT 将仅显示歌词
    </div>
  );
}
