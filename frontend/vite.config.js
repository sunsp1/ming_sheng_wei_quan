import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Vite 配置：/api 请求代理到 Django 后端（127.0.0.1:8000）
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
})
