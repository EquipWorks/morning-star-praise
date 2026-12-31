import { defineConfig, type Plugin } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import path from 'node:path'

// The Remotion composition (WorshipVideo.tsx) lives in ../remotion/src/ so
// the Remotion CLI can bundle it for MP4 rendering. We also import it
// directly from the frontend for the @remotion/player embed. Vite's dev
// server blocks reads outside the project root by default, so whitelist
// the remotion project under server.fs.allow.
const REMOTION_DIR = path.resolve(__dirname, '../remotion')

// MSP_NO_VIDEO=1 (scripts/build_release.py sets it for the release ZIP) builds
// the pages without any Remotion code: @remotion/player and the composition
// are replaced by the stubs in src/video-stubs/, and the Video page explains how
// to add the video part. Once it is installed, "msp serve" builds the pages again.
const noVideo = process.env.MSP_NO_VIDEO === '1'

// Resolve the composition's packages from this project's node_modules, so the
// pages build without installing the video renderer in ../remotion.
const compositionDeps: Plugin = {
  name: 'composition-deps',
  enforce: 'pre',
  resolveId(source, importer, options) {
    const inComposition = importer && path.resolve(importer).startsWith(path.join(REMOTION_DIR, 'src'))
    if (!inComposition || source.startsWith('.') || path.isAbsolute(source)) return null
    return this.resolve(source, path.resolve(__dirname, 'src/main.tsx'), { ...options, skipSelf: true })
  },
}

export default defineConfig({
  plugins: [compositionDeps, react(), tailwindcss()],
  define: { __VIDEO_PREVIEW__: JSON.stringify(!noVideo) },
  resolve: {
    alias: {
      '@remotion-composition': noVideo
        ? path.resolve(__dirname, 'src/video-stubs')
        : path.resolve(REMOTION_DIR, 'src'),
      ...(noVideo ? { '@remotion/player': path.resolve(__dirname, 'src/video-stubs/remotion-player') } : {}),
      // Force a single React copy. WorshipVideo.tsx is imported from
      // ../remotion/src, which has its own node_modules/react — without
      // this alias, Vite can end up bundling two React instances and
      // every hook call inside the composition throws "Invalid hook call".
      react: path.resolve(__dirname, 'node_modules/react'),
      'react-dom': path.resolve(__dirname, 'node_modules/react-dom'),
    },
    dedupe: ['react', 'react-dom', 'remotion'],
  },
  build: {
    // The pages contain code of these packages, whose licenses ask for their notices.
    license: { fileName: 'third-party-licenses.md' },
  },
  server: {
    fs: {
      allow: [path.resolve(__dirname), REMOTION_DIR],
    },
    proxy: {
      '/api': 'http://localhost:8000',
      '/static': 'http://localhost:8000',
    },
  },
  preview: {
    host: '127.0.0.1',
    port: 5173,
    strictPort: true,
    proxy: {
      '/api': 'http://localhost:8000',
      '/static': 'http://localhost:8000',
    },
  },
})
