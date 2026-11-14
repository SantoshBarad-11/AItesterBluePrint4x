import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// The FastAPI backend owns :8000. Everything the UI calls lives under /api and is
// forwarded unchanged (no rewrite), so the browser never needs CORS or a hard-coded host.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5174,
    strictPort: true,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
})
