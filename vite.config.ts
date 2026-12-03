import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
// В dev запросы /api уходят на бэкенд (по умолчанию FastAPI на :8000 или `npm run sim`)
export default defineConfig({
  plugins: [react()],
  server: { proxy: { '/api': process.env.VITE_PROXY ?? 'http://localhost:8000' } },
})
