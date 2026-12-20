import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'

// Ключ X-API-Key добавляется на стороне dev-сервера, в браузер он не попадает.
// В проде то же делает reverse-proxy (nginx) перед бэкендом.
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  const target = env.VITE_PROXY || 'http://localhost:8000'
  const apiKey = env.SERVERGUARD_API_KEY || ''
  return {
    plugins: [react()],
    server: {
      proxy: {
        '/api': {
          target, changeOrigin: true,
          configure: (proxy) => {
            proxy.on('proxyReq', (req) => { if (apiKey) req.setHeader('X-API-Key', apiKey) })
          },
        },
      },
    },
  }
})
