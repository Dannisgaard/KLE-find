import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// In development the API runs in docker compose on port 8000. The browser talks to Vite,
// and Vite forwards /api and /health, so no CORS is needed. In production nginx does the same.
export default defineConfig({
  plugins: [vue()],
  build: {
    // Two pages in one build: the start page and the LLM log.
    rollupOptions: {
      input: { main: 'index.html', log: 'log.html' },
    },
  },
  server: {
    proxy: {
      '/api': 'http://localhost:8000',
      '/health': 'http://localhost:8000',
    },
  },
})
