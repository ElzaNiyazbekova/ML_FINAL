import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig({
  publicDir: false,
  plugins: [react(), tailwindcss()],
  server: {
    watch: { usePolling: Boolean(process.env.API_TARGET) },
    proxy: { '/api': process.env.API_TARGET || 'http://127.0.0.1:8012' },
  },
})
