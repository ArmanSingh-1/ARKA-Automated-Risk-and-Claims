import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import { VitePWA } from 'vite-plugin-pwa'
import path from 'path'
import { fileURLToPath } from 'url'

const __dirname = path.dirname(fileURLToPath(import.meta.url))

export default defineConfig({
  root: __dirname,
  server: {
    port: 5173,
  },
  build: {
    rollupOptions: {
      output: {
        // Keep big third-party libraries in their own, long-cached chunks.
        manualChunks(id) {
          if (!id.includes('node_modules')) return undefined
          if (/node_modules\/(react|react-dom|react-router|react-router-dom|scheduler)\//.test(id)) return 'react'
          if (/node_modules\/@supabase\//.test(id)) return 'supabase'
          return undefined
        },
      },
    },
  },
  plugins: [
    react(),
    VitePWA({
      registerType: 'autoUpdate',
      // Serve the static public/manifest.webmanifest instead of auto-generating
      manifest: false,
      injectRegister: 'auto',
      // Enable service worker registration in dev so beforeinstallprompt fires on localhost
      devOptions: {
        enabled: true,
        type: 'module',
      },
      workbox: {
        globPatterns: ['**/*.{js,css,html,svg,woff2,webp}'],
        // Large photographic backgrounds are fetched on demand, not precached.
        maximumFileSizeToCacheInBytes: 1024 * 1024,
        globIgnores: ['**/bg*.webp'],
        runtimeCaching: [
          {
            // Supabase responses carry private, per-user data (profiles, claims, auth
            // tokens). They must always hit the network — never the service-worker
            // cache, which could show stale state or leak data on shared devices.
            urlPattern: /^https:\/\/[^/]*\.supabase\.(co|in)\/.*/i,
            handler: 'NetworkOnly',
          },
          {
            urlPattern: /^https:\/\/fonts\.googleapis\.com\/.*/i,
            handler: 'StaleWhileRevalidate',
            options: { cacheName: 'google-fonts' },
          },
        ],
      },
    })
  ]
})
