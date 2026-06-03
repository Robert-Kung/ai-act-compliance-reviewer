import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import path from 'path';
import {defineConfig, loadEnv} from 'vite';

export default defineConfig(({mode}) => {
  const env = loadEnv(mode, '.', '');
  return {
    plugins: [react(), tailwindcss()],
    define: {
      'process.env.GEMINI_API_KEY': JSON.stringify(env.GEMINI_API_KEY),
    },
    resolve: {
      alias: {
        '@': path.resolve(__dirname, '.'),
      },
    },
    server: {
      allowedHosts: ['aiactguardian.rouqikong.com'],
      hmr: process.env.DISABLE_HMR !== 'true',
      // Disable file watching when DISABLE_HMR is true to save CPU during agent edits.
      // Otherwise: still watch src/ but ignore tests/ + Playwright artefacts to keep
      // E2E runs stable (Vite was forcing page reloads when test files mutated mid-run).
      watch: process.env.DISABLE_HMR === 'true'
        ? null
        : {
            ignored: [
              '**/tests/**',
              '**/test-results/**',
              '**/playwright-report/**',
              '**/.git/**',
              '**/node_modules/**',
            ],
          },
      // Proxy API and WebSocket requests to the Python FastAPI backend
      proxy: {
        '/api/v1': {
          target: process.env.VITE_PROXY_TARGET || 'http://localhost:8000',
          changeOrigin: true,
        },
        '/ws/v1': {
          target: (process.env.VITE_PROXY_TARGET || 'http://localhost:8000').replace('http', 'ws'),
          ws: true,
          changeOrigin: true,
        },
      },
    },
  };
});
