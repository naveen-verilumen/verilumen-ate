import path from 'path'
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      '@verilumen/ui': path.resolve(__dirname, '../../../packages/verilumen_ui'),
    },
  },
  server: {
    port: 5179,
    proxy: {
      '/api': 'http://127.0.0.1:8009',
      '/health': 'http://127.0.0.1:8009',
    },
  },
})
