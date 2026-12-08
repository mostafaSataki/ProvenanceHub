import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    port: 3336,
    allowedHosts: true,
    proxy: {
      '/api': {
        target: process.env.VITE_PLATFORM_API_URL || 'http://localhost:8336',
        changeOrigin: true,
      },
    },
  },
})
